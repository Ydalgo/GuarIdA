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
    currentPhase: 4,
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

  function formatHumanError(msg) {
    const raw = String(msg || "Error inesperado");
    const low = raw.toLowerCase();
    if (low.includes("sha-256") || low.includes("fail-closed") || low.includes("integridad")) {
      return {
        que: "Se detuvo la descarga o carga por seguridad.",
        porque: "Falta el hash SHA-256 esperado o no coincide.",
        hacer: "Elige un modelo con SHA-256 verificado o reintenta la descarga.",
        detalles: raw,
      };
    }
    if (low.includes("búnker") || low.includes("bunker") || low.includes("offline")) {
      return {
        que: "La operación requiere red y el modo Búnker está cerrado.",
        porque: "El aislamiento offline bloquea conexiones salientes.",
        hacer: "Abre el Búnker temporalmente arriba a la izquierda o usa recursos locales.",
        detalles: raw,
      };
    }
    if (low.includes("401") || low.includes("403") || low.includes("acceso") || low.includes("permiso")) {
      return {
        que: "Acceso restringido por seguridad.",
        porque: "Falta autorización válida o tu rol no permite esta acción.",
        hacer: "Inicia sesión con el código de acceso o solicita permiso de administrador.",
        detalles: raw,
      };
    }
    return {
      que: "No se pudo completar la acción.",
      porque: "Ocurrió un error al procesar la solicitud.",
      hacer: "Comprueba los datos o revisa el diagnóstico en Ajustes.",
      detalles: raw,
    };
  }

  function showToast(msg, tipo = "info") {
    const cont = $("toast-container");
    if (!cont) return;
    const el = document.createElement("div");
    el.className = `toast toast-${tipo}`;
    if (tipo === "error") {
      const h = formatHumanError(msg);
      el.classList.add("toast-human-error");
      el.innerHTML =
        `<div><strong>Qué pasó:</strong> ${esc(h.que)}</div>` +
        `<div><strong>Por qué:</strong> ${esc(h.porque)}</div>` +
        `<div><strong>Qué hacer:</strong> ${esc(h.hacer)}</div>` +
        `<details><summary>Detalles técnicos</summary><div>${esc(h.detalles)}</div></details>`;
      cont.appendChild(el);
      setTimeout(() => el.remove(), 7500);
      return;
    }
    el.textContent = msg;
    cont.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  async function api(path, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const resp = await fetch(path, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Error HTTP ${resp.status}`);
    }
    return data;
  }

  function fmtInt(n) {
    return Number(n || 0).toLocaleString("es-ES");
  }

  function renderMarkdown(text) {
    const raw = String(text || "");
    const parts = raw.split(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g);
    let html = "";
    for (let i = 0; i < parts.length; i += 3) {
      const prose = parts[i] || "";
      html += formatProse(prose);
      if (i + 2 < parts.length) {
        const lang = esc(parts[i + 1] || "code");
        const code = esc(parts[i + 2].replace(/\n$/, ""));
        html += `
          <div class="code-block-wrap">
            <div class="code-block-head">
              <span>${lang}</span>
              <button class="btn-link btn-copy-code" type="button">Copiar</button>
            </div>
            <pre><code>${code}</code></pre>
          </div>
        `;
      }
    }
    return html;
  }

  function formatInlineMarkdown(escapedLine) {
    return escapedLine
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  }

  function isMarkdownTableRow(line) {
    const t = (line || "").trim();
    return t.startsWith("|") && t.endsWith("|") && t.split("|").length >= 3;
  }

  function isMarkdownTableSep(line) {
    const t = (line || "").trim();
    return isMarkdownTableRow(t) && /^[\s|:\-]+$/.test(t);
  }

  function parseTableCells(line) {
    const raw = (line || "").trim();
    const inner = raw.slice(1, -1);
    return inner.split("|").map((c) => c.trim());
  }

  function formatProse(text) {
    const escaped = esc(text);
    const lines = escaped.split(/\r?\n/);
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const trimmed = lines[i].trim();

      if (!trimmed) {
        i += 1;
        continue;
      }

      // Tablas Markdown (tolera lineas en blanco entre filas que suelen emitir modelos pequenos)
      if (isMarkdownTableRow(trimmed)) {
        const tableRows = [];
        let j = i;
        while (j < lines.length) {
          const cur = lines[j].trim();
          if (isMarkdownTableRow(cur)) {
            tableRows.push(cur);
            j += 1;
          } else if (!cur && j + 1 < lines.length && isMarkdownTableRow(lines[j + 1].trim())) {
            j += 1;
          } else {
            break;
          }
        }
        if (tableRows.length >= 2) {
          let headerCells = null;
          let bodyStart = 0;
          if (isMarkdownTableSep(tableRows[1])) {
            headerCells = parseTableCells(tableRows[0]);
            bodyStart = 2;
          } else if (!isMarkdownTableSep(tableRows[0])) {
            headerCells = parseTableCells(tableRows[0]);
            bodyStart = 1;
          }
          let tbl = '<div class="md-table-wrap"><table class="md-table">';
          if (headerCells) {
            tbl += "<thead><tr>" + headerCells.map((c) => `<th>${formatInlineMarkdown(c)}</th>`).join("") + "</tr></thead>";
          }
          tbl += "<tbody>";
          for (let r = bodyStart; r < tableRows.length; r++) {
            if (isMarkdownTableSep(tableRows[r])) continue;
            const cells = parseTableCells(tableRows[r]);
            tbl += "<tr>" + cells.map((c) => `<td>${formatInlineMarkdown(c)}</td>`).join("") + "</tr>";
          }
          tbl += "</tbody></table></div>";
          out.push(tbl);
          i = j;
          continue;
        }
      }

      // Listas no ordenadas (- o *)
      if (/^[-*•]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
          items.push(`<li>${formatInlineMarkdown(lines[i].trim().replace(/^[-*•]\s+/, ""))}</li>`);
          i += 1;
        }
        out.push(`<ul class="md-list">${items.join("")}</ul>`);
        continue;
      }

      // Listas ordenadas (1. 2. ...)
      if (/^\d+\.\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(`<li>${formatInlineMarkdown(lines[i].trim().replace(/^\d+\.\s+/, ""))}</li>`);
          i += 1;
        }
        out.push(`<ol class="md-list">${items.join("")}</ol>`);
        continue;
      }

      if (trimmed === "---" || trimmed === "***") {
        out.push('<hr class="md-hr"/>');
      } else if (trimmed.startsWith("&gt; ")) {
        out.push(`<blockquote class="md-quote">${formatInlineMarkdown(trimmed.slice(5))}</blockquote>`);
      } else if (trimmed.startsWith("#### ")) {
        out.push(`<h4 class="md-h4">${formatInlineMarkdown(trimmed.slice(5))}</h4>`);
      } else if (trimmed.startsWith("### ")) {
        out.push(`<h3 class="md-h3">${formatInlineMarkdown(trimmed.slice(4))}</h3>`);
      } else if (trimmed.startsWith("## ")) {
        out.push(`<h2 class="md-h2">${formatInlineMarkdown(trimmed.slice(3))}</h2>`);
      } else if (trimmed.startsWith("# ")) {
        out.push(`<h1 class="md-h1">${formatInlineMarkdown(trimmed.slice(2))}</h1>`);
      } else {
        out.push(`<p>${formatInlineMarkdown(trimmed)}</p>`);
      }
      i += 1;
    }

    return out.join("");
  }

  // --- Tema (Modo Blanco por defecto + Skin Oscura) y Modo Cuaderno Limpio ---

  function applyTheme(themeName) {
    const next = themeName === "dark" ? "dark" : "light";
    state.theme = next;
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("guarida_theme", next);
    } catch (_) {}
    const iconEl = $("theme-icon");
    const lblEl = $("theme-label");
    if (iconEl) iconEl.innerHTML = next === "dark" ? "&#9728;" : "&#9790;";
    if (lblEl) lblEl.textContent = next === "dark" ? "Claro" : "Oscura";
  }

  function setLeftRailVisible(visible) {
    const rail = $("book-rail") || document.querySelector(".book-rail");
    const split = $("splitter-left");
    const btn = $("btn-toggle-left-rail");
    if (rail) rail.classList.toggle("hidden", !visible);
    if (split) split.classList.toggle("hidden", !visible);
    if (btn) btn.classList.toggle("active", visible);
  }

  function setRightActivityVisible(visible, manual = false) {
    const panel = $("right-activity-panel");
    const split = $("splitter-right");
    const btn = $("btn-toggle-activity");
    if (manual) state.rightPanelUserClosed = !visible;
    if (panel) panel.classList.toggle("hidden", !visible);
    if (split) split.classList.toggle("hidden", !visible);
    if (btn) btn.classList.toggle("active", visible);
  }

  let _aiMilestoneLastFetch = 0;
  let _aiMilestoneCurrent = null;

  async function refreshAiMilestoneTicker(forceNext = false) {
    const el = $("right-ai-milestone-banner");
    if (!el) return;
    const now = Date.now();
    if (!forceNext && _aiMilestoneCurrent && (now - _aiMilestoneLastFetch) < 18000) {
      return;
    }
    _aiMilestoneLastFetch = now;
    try {
      const data = await api("/api/analytics/ai-milestone?avanzar=1");
      _aiMilestoneCurrent = data;
      const lbl = data.idioma === "es" ? "Hito de la IA" : "AI Milestone";
      el.innerHTML = `
        <div class="ai-milestone-head">
          <span>&#9733; ${lbl} · ${esc(String(data.anio || ""))}</span>
          <span class="muted-text">${Number(data.indice || 0)}/${Number(data.total || 0)}</span>
        </div>
        <div class="ai-milestone-title">${esc(data.titulo || "")}</div>
        <div>${esc(data.descripcion || "")}</div>
      `;
    } catch (_) {
      // Silencioso si no esta disponible
    }
  }

  function syncRightActivityState(activeDownloadsCount = 0, activeCalCount = 0) {
    const dlHidden = $("global-download-banner")?.classList.contains("hidden");
    const calHidden = $("right-calibration-banner")?.classList.contains("hidden");
    const updHidden = $("updates-live-banner")?.classList.contains("hidden");
    const detailHidden = $("right-model-detail")?.classList.contains("hidden") !== false;
    const hasContent = !dlHidden || !calHidden || !updHidden || !detailHidden;
    const emptyEl = $("right-activity-empty");
    if (emptyEl) emptyEl.classList.toggle("hidden", hasContent);
    const milestoneEl = $("right-ai-milestone-banner");
    if (milestoneEl) {
      milestoneEl.classList.toggle("hidden", !hasContent);
      if (hasContent) {
        refreshAiMilestoneTicker(false);
      }
    }
    const badge = $("activity-count-badge");
    if (badge) {
      const count = activeDownloadsCount + activeCalCount || (!dlHidden ? 1 : 0) + (!calHidden ? 1 : 0) + (!updHidden ? 1 : 0);
      badge.textContent = String(count);
      badge.className = `badge ${count > 0 ? "badge-indigo" : "badge-muted"}`;
    }
    if ((activeDownloadsCount > 0 || activeCalCount > 0) && !state.rightPanelUserClosed) {
      setRightActivityVisible(true, false);
    }
  }

  function initWorkbenchSplitters() {
    const bindSplitter = (splitId, targetEl, isRight) => {
      const split = $(splitId);
      if (!split || !targetEl) return;
      split.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        split.classList.add("is-dragging");
        const startX = ev.clientX;
        const startW = targetEl.getBoundingClientRect().width;
        const onMove = (mEv) => {
          const dx = mEv.clientX - startX;
          const nextW = isRight ? startW - dx : startW + dx;
          const clamped = isRight
            ? Math.max(260, Math.min(560, nextW))
            : Math.max(180, Math.min(440, nextW));
          targetEl.style.width = `${clamped}px`;
        };
        const onUp = () => {
          split.classList.remove("is-dragging");
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
    };
    bindSplitter("splitter-left", $("book-rail") || document.querySelector(".book-rail"), false);
    bindSplitter("splitter-right", $("right-activity-panel"), true);
  }

  function updateConfigToggleButton(visible) {
    const btn = $("btn-toggle-phases");
    if (!btn) return;
    const enConfig = typeof visible === "boolean"
      ? visible
      : state.currentPhase !== 4;
    btn.classList.toggle("active", enConfig);
    const fases = state.book?.fases || [];
    const fasesVisibles = fases;
    const doneVisibles = fasesVisibles.filter((f) => f.completada).length;
    const totalVisibles = fasesVisibles.length || 5;
    const locales = (state.models || []).filter((m) => m.en_disco && m.categoria !== "embedding");
    const calCount = locales.filter((m) => {
      const af = m.afinamiento || {};
      return af.precision_pct != null && af.tok_s_medido && Number(af.tok_s_medido) > 0 && Boolean(m.cam_ficha);
    }).length;
    const progTxt = state.book ? `${doneVisibles}/${totalVisibles}` : "5";
    const calSuffix = locales.length > 0 ? ` · ${calCount}/${locales.length} cal.` : "";
    btn.innerHTML = enConfig
      ? `&larr; Volver al Chat`
      : `&#9881; Configuración (${progTxt}${calSuffix})`;
    btn.title = enConfig
      ? "Volver a la vista de Chat"
      : `Fases completadas: ${progTxt}${locales.length > 0 ? ` · Modelos 3-en-1 calibrados: ${calCount}/${locales.length}` : ""}`;
  }

  function setPhasesRailVisible(visible) {
    const enConfig = state.currentPhase !== 4;
    document.body.classList.toggle("workspace-clean-mode", !(visible || enConfig));
    setLeftRailVisible(visible);
    updateConfigToggleButton(enConfig);
  }

  async function loadBook(autoJumpToCurrent = false) {
    const data = await api("/api/phases");
    state.book = data;
    if (data.fase_actual && data.fase_actual !== 4) {
      state.lastConfigPhase = data.fase_actual;
    }
    if (autoJumpToCurrent) {
      state.currentPhase = 4;
      renderBookRail();
      openPhase(4, true, true);
      setPhasesRailVisible(false);
      return;
    }
    renderBookRail();
    openPhase(state.currentPhase, true, state.currentPhase === 4);
    const rail = document.querySelector(".book-rail");
    setPhasesRailVisible(rail ? !rail.classList.contains("hidden") : false);
  }

  function renderBookRail() {
    if (!state.book) return;
    const fases = state.book.fases || [];
    const fasesVisibles = fases;
    const doneVisibles = fasesVisibles.filter((f) => f.completada).length;
    $("book-progress-count").textContent = `${doneVisibles}/${fasesVisibles.length || 5}`;

    const segs = $("topbar-progress-segments");
    if (segs) {
      segs.innerHTML = fasesVisibles
        .map((f, idx) => {
          const cls = f.completada ? "done" : f.num === state.currentPhase ? "current" : "";
          return `<span class="progress-seg ${cls}" title="Fase ${idx + 1}: ${esc(f.titulo)}"></span>`;
        })
        .join("");
    }

    const list = $("book-phases-list");
    if (!list) return;
    list.innerHTML = fasesVisibles
      .map((f, idx) => {
        const pasoNum = idx + 1;
        const clsList = ["book-phase-item"];
        if (f.completada) clsList.push("done");
        else if (f.desbloqueada) clsList.push("current");
        else clsList.push("locked");
        if (f.num === state.currentPhase) clsList.push("active");

        const icon = f.completada ? "&#10003;" : f.desbloqueada ? String(pasoNum) : "&#128274;";
        const sub = f.completada ? f.resumen : f.desbloqueada ? (f.resumen_vivo || "Pendiente") : "Bloqueada";
        return `
          <button type="button" class="${clsList.join(" ")}" data-phase-nav="${f.num}">
            <span class="book-phase-top">
              <span class="book-phase-icon">${icon}</span>
              <span>${pasoNum}. ${esc(f.titulo)}</span>
            </span>
            <span class="book-phase-sub">${esc(sub)}</span>
          </button>
        `;
      })
      .join("");

    list.querySelectorAll("[data-phase-nav]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const num = Number(btn.getAttribute("data-phase-nav"));
        openPhase(num, false);
      });
    });

    const curIdx = fasesVisibles.findIndex((f) => f.num === state.currentPhase);
    const curObj = curIdx >= 0 ? fasesVisibles[curIdx] : null;
    if (curObj && $("topbar-phase-pill")) {
      $("topbar-phase-pill").textContent = `Fase ${curIdx + 1} de ${fasesVisibles.length} · ${curObj.titulo}`;
    }

    // Actualizar dinamicamente la paginacion "PÁGINA X DE Y" de cada vista segun las fases visibles
    fasesVisibles.forEach((f, idx) => {
      const view = document.querySelector(`.phase-page[data-phase="${f.num}"]`);
      const kicker = view?.querySelector(".phase-kicker");
      if (kicker) {
        kicker.textContent = `PÁGINA ${idx + 1} DE ${fasesVisibles.length}`;
      }
    });

    // Actualizar botones de completar fase con requisitos
    fases.forEach((f) => {
      const nextBtn = document.querySelector(`[data-complete-phase="${f.num}"]`);
      if (!nextBtn) return;
      if (f.num === 1) {
        const pendingSel = getPendingSelectedModels();
        if (pendingSel.length > 0) {
          nextBtn.disabled = false;
          nextBtn.textContent = `Descargar seleccionados (${pendingSel.length}) y pasar a Afinamiento →`;
          nextBtn.title = "Descargará automáticamente los modelos que seleccionaste.";
          return;
        }
        nextBtn.textContent = "Completar Fase 1 y pasar a Afinamiento →";
      }
      nextBtn.disabled = !f.requisitos_ok;
      nextBtn.title = f.requisitos_ok ? "" : f.motivo_bloqueo || "Faltan requisitos";
    });
    updateConfigToggleButton();
  }

  function getPendingSelectedModels() {
    if (!state.selectedRecModels.size) return [];
    const enDisco = new Set(state.models.filter((m) => m.en_disco).map((m) => m.id));
    return Array.from(state.selectedRecModels).filter((id) => !enDisco.has(id));
  }

  function switchPhase4SubTab(tab) {
    const isIde = tab === "ide";
    $("phase4-panel-chat")?.classList.toggle("hidden", isIde);
    $("phase4-panel-ide")?.classList.toggle("hidden", !isIde);
    $("btn-phase4-tab-chat")?.classList.toggle("btn-primary", !isIde);
    $("btn-phase4-tab-chat")?.classList.toggle("btn-outline", isIde);
    $("btn-phase4-tab-ide")?.classList.toggle("btn-primary", isIde);
    $("btn-phase4-tab-ide")?.classList.toggle("btn-outline", !isIde);
    if (isIde) {
      renderAstProjectsSelect();
      if (state.activeProjectId) {
        loadProjectFilesAndAst(state.activeProjectId);
      } else {
        renderAstEmptyProjectState();
      }
    }
  }

  function openPhase(num, silent = false, bypassLock = false) {
    const fases = state.book?.fases || [];
    const target = fases.find((f) => f.num === num);
    if (!bypassLock && num !== 4 && target && !target.desbloqueada) {
      if (!silent) {
        showToast(
          `Esta página aún está cerrada. Completa primero la Fase ${state.book?.fase_actual || num - 1}.`,
          "info"
        );
      }
      return;
    }

    if (num !== 4) {
      state.lastConfigPhase = num;
    }
    state.currentPhase = num;
    const isChat = num === 4;
    document.body.classList.toggle("is-chat-view", isChat);
    const railEl = $("book-rail") || document.querySelector(".book-rail");
    const railOpen = railEl ? !railEl.classList.contains("hidden") : false;
    document.body.classList.toggle("workspace-clean-mode", isChat && !railOpen);
    updateConfigToggleButton(!isChat);
    document.querySelectorAll(".phase-page").forEach((el) => {
      el.classList.toggle("active", Number(el.getAttribute("data-phase")) === num);
    });
    renderBookRail();

    if (num === 1) {
      loadRecommendations();
      loadTools();
      loadCatalog();
    }
    if (num === 2) {
      loadCatalog();
      loadFineTuning();
    }
    if (num === 3) {
      refreshTunnelStatus();
      refreshStatus();
    }
    if (num === 4) {
      loadProjects();
      loadSessions();
    }
    if (num === 5) {
      loadMemory();
      refreshOpenCodeStatus();
      refreshCoordinadorStatus();
      refreshMultiAgentStatus();
      loadCatalog();
    }
  }

  async function completePhase(num) {
    try {
      if (num === 1) {
        const llamaTool = state.tools.find((t) => t.id === "llama-server");
        if (llamaTool && !llamaTool.instalada) {
          showToast("Instalando motor local llama-server antes de continuar...", "info");
          const toolRes = await api("/api/tools/download", {
            method: "POST",
            body: JSON.stringify({ herramienta_id: "llama-server" }),
          });
          state.tools = toolRes.herramientas || [];
          renderPhase3Tools();
          await loadBook(false);
        }
        const pendingSel = getPendingSelectedModels();
        if (pendingSel.length > 0) {
          state.autoAdvancePhase3 = true;
          state.downloadsModelFilter = "selected";
          document.querySelectorAll("#downloads-model-filters .filter-btn").forEach((b) => {
            b.classList.toggle("active", b.getAttribute("data-filter") === "selected");
          });
          renderPhase3Models();
          showToast(
            `Descargando ${pendingSel.length} modelo(s) seleccionado(s) para pasar a Afinamiento...`,
            "info"
          );
          await api("/api/models/download-selected", {
            method: "POST",
            body: JSON.stringify({ modelos: pendingSel, async: true }),
          });
          startDownloadPolling();
          return;
        }
      }

      const data = await api("/api/phases/complete", {
        method: "POST",
        body: JSON.stringify({ fase_num: num }),
      });
      state.book = data;
      const nextPhase = Math.min(5, num + 1);
      if (num < 5) {
        state.currentPhase = nextPhase;
        renderBookRail();
        openPhase(nextPhase, true);
        showToast(`Fase ${num} completada. Pasando a la siguiente fase.`, "ok");
      } else {
        state.currentPhase = 4;
        renderBookRail();
        openPhase(4, true);
        setPhasesRailVisible(false);
        showToast("Libro de GuarIdA completado al 100%. Abriendo terminal de Chat (puedes volver a mostrar las fases arriba).", "ok");
      }
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  // --- Estado del Sistema y Hardware (Fase 1 + Inspector opcional) ---

  function updateStatusUI(status) {
    state.status = status;
    const hw = status.hardware || {};
    const tel = status.telemetria || {};
    const srv = status.servidor || {};
    const tier = status.tier || {};
    const priv = status.privacidad || {};

    if ($("privacy-mode-label")) {
      $("privacy-mode-label").textContent = priv.modo || "estandar";
    }

    const bunker = status.bunker || { cerrado: true };
    const bunkerCerrado = bunker.cerrado !== false;
    const topBunkerBtn = $("btn-bunker-toggle-top");
    if (topBunkerBtn) {
      topBunkerBtn.className = bunkerCerrado
        ? "pill pill-offline bunker-pill-btn"
        : "pill pill-bunker-open bunker-pill-btn";
      topBunkerBtn.title = bunkerCerrado
        ? "Búnker cerrado (100% offline por defecto). Clic para abrir en modo desarrollo."
        : "Búnker abierto (modo desarrollo/red activo). Clic para volver a cerrar.";
      topBunkerBtn.innerHTML = bunkerCerrado
        ? `<span class="dot dot-emerald"></span> <span id="bunker-top-label">Búnker cerrado</span>`
        : `<span class="dot dot-amber"></span> <span id="bunker-top-label">Búnker abierto</span>`;
    }
    const p7Badge = $("phase7-bunker-badge");
    if (p7Badge) {
      p7Badge.className = bunkerCerrado ? "badge badge-emerald" : "badge badge-amber";
      p7Badge.textContent = bunkerCerrado
        ? "Búnker cerrado · 100% Offline"
        : "Búnker abierto · Desarrollo / Red";
    }
    if ($("bunker-mode-label")) {
      $("bunker-mode-label").textContent = bunkerCerrado
        ? "Cerrado (Offline)"
        : "Abierto (Desarrollo)";
    }
    const idleShutdownOn = status.cierre_inactividad_activo !== false;
    if ($("idle-shutdown-label")) {
      $("idle-shutdown-label").textContent = idleShutdownOn
        ? "Activo (30 min)"
        : "Desactivado (Siempre abierto)";
    }
    const chkWeb = $("chk-web-search");
    if (chkWeb) {
      chkWeb.disabled = bunkerCerrado;
      if (bunkerCerrado) chkWeb.checked = false;
      chkWeb.title = bunkerCerrado
        ? "No se puede consultar a internet mientras el Modo Búnker esté activo."
        : "Autorizar consulta a internet para obtener información actualizada";
    }
    const webPill = $("btn-web-auth-pill");
    if (webPill) {
      webPill.classList.toggle("hidden", bunkerCerrado);
      const activoWeb = !bunkerCerrado && Boolean(chkWeb?.checked);
      webPill.textContent = activoWeb ? "🌐 Web: ON" : "🌐 Web: OFF";
      webPill.classList.toggle("pill-active", activoWeb);
    }
    const discEl = $("composer-disclaimer");
    if (discEl) {
      discEl.textContent = bunkerCerrado
        ? "GuarIdA ejecuta tus modelos 100 % en local. Comprueba siempre las respuestas y referencias citadas. No se podrá consultar a internet mientras el búnker esté activo."
        : "GuarIdA ejecuta tus modelos 100 % en local. Comprueba siempre las respuestas y referencias citadas. Búnker abierto: puedes autorizar consultas a internet desde las opciones del chat o con /web.";
    }

    renderUpdatesBanner(status.actualizaciones, bunkerCerrado);
    renderPhase3Tools();

    const activo = Boolean(srv.activo || srv.disponible_http);
    const pill = $("server-status-pill");
    const inspBadge = $("inspector-srv-badge");
    const modNombre = srv.modelo_activo_id || (srv.modelo ? srv.modelo.split(/[\\/]/).pop() : "");
    if (pill) {
      if (activo) {
        pill.className = "pill pill-active";
        pill.innerHTML = `<span class="dot dot-emerald"></span> ${esc(modNombre || "MOTOR ACTIVO")}`;
      } else {
        pill.className = "pill pill-muted";
        pill.innerHTML = `<span class="dot dot-muted"></span> MOTOR EN ESPERA`;
      }
    }
    if (inspBadge) {
      inspBadge.className = activo ? "badge badge-emerald" : "badge badge-muted";
      inspBadge.textContent = activo ? "ACTIVO" : "DETENIDO";
    }

    $("srv-model").textContent = modNombre || "--";
    $("srv-endpoint").textContent = srv.base_url || "--";
    $("srv-pid").textContent = srv.pid ? `${srv.pid} (${srv.uptime_segundos || 0}s)` : "--";
    $("srv-ngl-ctx").textContent =
      srv.n_gpu_layers != null ? `ngl=${srv.n_gpu_layers} | c=${srv.ctx_size || "--"}` : "--";

    $("tel-cpu-cores").textContent = tel.nucleos_cpu ? `(${tel.nucleos_cpu})` : "";
    $("tel-cpu-val").textContent = `${(tel.cpu_pct ?? 0).toFixed(1)}%`;
    $("bar-cpu").style.width = `${Math.min(100, Math.max(0, tel.cpu_pct ?? 0))}%`;

    $("tel-ram-val").textContent = `${(tel.ram_usada_gb ?? 0).toFixed(1)} / ${(tel.ram_total_gb ?? 0).toFixed(1)} GB`;
    $("bar-ram").style.width = `${Math.min(100, Math.max(0, tel.ram_pct ?? 0))}%`;

    const vramTot = tel.vram_total_gb || 0;
    const vramPct = vramTot > 0 ? ((tel.vram_usada_gb || 0) / vramTot) * 100 : 0;
    $("tel-vram-val").textContent = vramTot > 0
      ? `${(tel.vram_usada_gb ?? 0).toFixed(1)} / ${vramTot.toFixed(1)} GB`
      : "CPU Pura";
    $("bar-vram").style.width = `${Math.min(100, Math.max(0, vramPct))}%`;

    $("tel-disk-val").textContent = `${(tel.disco_libre_gb ?? 0).toFixed(1)} GB libres`;
    $("bar-disk").style.width = `${Math.min(100, Math.max(0, tel.disco_pct ?? 0))}%`;

    $("inspector-temp-badge").textContent = tel.temperatura_c != null ? `${tel.temperatura_c.toFixed(1)} °C` : "N/D";
    $("hw-gpu-name").textContent = `${hw.nombre_gpu_principal || "CPU"} (${hw.tipo_gpu_principal || "CPU"})`;
    $("hw-hash").textContent = `SHA: ${(hw.hash_hardware || "").slice(0, 16)}...`;

    renderPhase1Hardware(hw, tel, tier, status.motores_recomendados);

    const pairSel = $("pair-select");
    if (pairSel) {
      const prevVal = pairSel.value;
      const parejas = status.parejas_recomendadas || [];
      const nextOptionsHtml = parejas
        .map((p) => {
          const tag = p.descargado_gen ? "Listo" : "Descargar al enviar";
          const vel = p.tok_s ? `~${Number(p.tok_s).toFixed(0)} tok/s` : "";
          return `<option value="${esc(p.modelo_gen_id)}" data-emb="${esc(p.modelo_emb_id || "bge-m3-q4")}">${esc(p.modelo_gen_id)} · ${vel} (${tag})</option>`;
        })
        .join("");
      if (pairSel.dataset.optionsHtml !== nextOptionsHtml) {
        pairSel.innerHTML = nextOptionsHtml;
        pairSel.dataset.optionsHtml = nextOptionsHtml;
        if (prevVal && [...pairSel.options].some((o) => o.value === prevVal)) {
          pairSel.value = prevVal;
        } else if (srv.modelo_activo_id && [...pairSel.options].some((o) => o.value === srv.modelo_activo_id)) {
          pairSel.value = srv.modelo_activo_id;
        }
      }
      pairSel.title = pairSel.selectedOptions[0]?.textContent || "";
    }

    if ($("hero-tier-badges")) {
      $("hero-tier-badges").innerHTML = [
        `<span class="badge badge-indigo">Nivel: ${esc((tier.tier || "local").toUpperCase())}</span>`,
        `<span class="badge badge-cyan">${esc(hw.nombre_gpu_principal || "CPU")}</span>`,
        `<span class="badge badge-emerald">${(hw.ram_total_gb ?? 0).toFixed(0)} GB RAM</span>`,
      ].join("");
    }
  }

  function renderPhase1Hardware(hw, tel, tier, motoresRec) {
    const cards = $("phase1-hw-cards");
    const tierBox = $("phase1-tier-box");
    if (!cards || !tierBox) return;
    cards.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-lbl">Procesador (CPU)</div>
        <div class="kpi-val">${esc(hw.nucleos_logicos || tel.nucleos_cpu || "--")} hilos</div>
        <div class="kpi-sub">${esc(hw.nombre_cpu || hw.arquitectura || "Local")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Memoria RAM</div>
        <div class="kpi-val">${(hw.ram_total_gb ?? tel.ram_total_gb ?? 0).toFixed(1)} GB</div>
        <div class="kpi-sub">Uso actual: ${(tel.ram_usada_gb ?? 0).toFixed(1)} GB</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Gráfica (VRAM / GTT)</div>
        <div class="kpi-val">${hw.tiene_aceleracion_gpu ? `${(hw.gtt_disponible_gb ?? 0).toFixed(1)} GB` : "Solo CPU"}</div>
        <div class="kpi-sub">${esc(hw.nombre_gpu_principal || "Sin GPU")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Disco libre</div>
        <div class="kpi-val">${(tel.disco_libre_gb ?? 0).toFixed(1)} GB</div>
        <div class="kpi-sub">Huella: ${esc((hw.hash_hardware || "").slice(0, 12))}</div>
      </div>
    `;
    const mp = motoresRec?.motor_principal;
    const motorHtml = mp
      ? `<div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border-subtle);font-size:12.5px;">
           <strong>Motor óptimo para tu hardware:</strong> ${esc(mp.nombre)} · <span class="badge badge-cyan">${esc(mp.formato_optimo)}</span>
           <div class="muted-text" style="margin-top:2px;">${esc(mp.motivo)} ${esc(motoresRec.recomendacion_moe || "")}</div>
         </div>`
      : "";
    tierBox.innerHTML = `
      <div class="row-between">
        <div>
          <strong>Perfil detectado: ${esc((tier.tier || "local").toUpperCase())}</strong>
          <p class="muted-text">${esc(tier.descripcion || "Hardware listo para inferencia 100% local.")}</p>
        </div>
        <span class="badge badge-emerald">Hardware verificado</span>
      </div>
      ${motorHtml}
    `;
  }

  async function refreshStatus() {
    const st = await api("/api/status");
    updateStatusUI(st);
    return st;
  }

  async function loadOsTuningStatus() {
    const openBtn = $("btn-open-os-tuning-modal");
    try {
      const ost = await api("/api/system/os-tuning");
      if (!ost || !ost.soportado) {
        openBtn?.classList.add("hidden");
        return;
      }
      openBtn?.classList.remove("hidden");
      const badge = $("phase1-os-tuning-badge");
      const btnApply = $("btn-phase1-os-tuning-apply");
      const btnRev = $("btn-phase1-os-tuning-revert");
      const necesitaOpt = Boolean(
        ost.requiere_optimizacion !== undefined ? ost.requiere_optimizacion : ost.tdr_bajo_para_ia
      );
      const planesOk = Boolean(ost.planes_energia_configurados);
      if (necesitaOpt) {
        if (openBtn) {
          openBtn.className = "btn btn-primary btn-sm";
          openBtn.textContent = "Optimización SO";
          openBtn.title = "Opcional: optimiza Windows una sola vez (gráfica, antivirus y temperatura)";
        }
        if (badge) {
          badge.className = "badge badge-amber";
          badge.textContent = ost.tdr_bajo_para_ia
            ? "Pendiente"
            : "Faltan perfiles térmicos";
        }
        btnApply?.classList.remove("hidden");
        btnRev?.classList.add("hidden");
      } else {
        if (openBtn) {
          openBtn.className = "btn btn-outline btn-sm";
          openBtn.textContent = "Optimización SO ✓";
          openBtn.title = "Windows optimizado (puedes ver detalles o revertir cuando quieras)";
        }
        if (badge) {
          badge.className = "badge badge-emerald";
          badge.textContent = planesOk
            ? "Aplicada (Turbo/Frío activos)"
            : "Aplicada";
        }
        btnApply?.classList.add("hidden");
        btnRev?.classList.remove("hidden");
      }
    } catch (_) {}
  }

  async function loadLocaleConfig() {
    const cfg = await api("/api/settings/locale");
    state.locale = cfg;
    if ($("locale-lang-select")) $("locale-lang-select").value = cfg.idioma || "es";
    if ($("locale-region-select")) $("locale-region-select").value = cfg.region_normativa || "ES_EU";
    if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa || "ES_EU";
    loadOsTuningStatus();
    if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion || "";
    applyLocaleUI(cfg.idioma || "es");
    return cfg;
  }

  function renderCompliancePill(cump) {
    if (!cump) return "";
    if (cump.es_sin_censura) {
      return `<span class="compliance-pill comp-unc" title="${esc(cump.resumen_legal || "")}">Sin censura · I+D Privado</span>`;
    }
    if (cump.estado === "CONFORME") {
      const regLabel =
        cump.region === "UK"
          ? "UK"
          : cump.region === "GLOBAL"
            ? "EE.UU./Global"
            : "EU AI Act";
      return `<span class="compliance-pill comp-ok" title="${esc(cump.resumen_legal || "")}">&#10003; Conforme ${esc(regLabel)}</span>`;
    }
    return `<span class="compliance-pill comp-warn" title="${esc(cump.resumen_legal || "")}">&#9888; Revisión (${esc(cump.licencia || "?")})</span>`;
  }

  // --- Fase 2: Recomendaciones por hardware ---

  async function loadRecommendations(objetivo = null) {
    const obj = objetivo || state.fineTuning?.objetivo_uso || "equilibrado";
    const data = await api(`/api/models/recommendations?objetivo=${encodeURIComponent(obj)}`);
    state.recommendations = data;
    if (Array.isArray(state.fineTuning?.modelos_preseleccionados)) {
      state.selectedRecModels = new Set(state.fineTuning.modelos_preseleccionados);
    }

    $("phase3-goal-group")?.querySelectorAll("[data-goal]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-goal") === obj);
    });
    if ($("phase3-hw-rec-banner")) {
      const recNames = (data.recomendado || []).slice(0, 3).map((r) => esc(r.nombre_legible)).join(", ");
      $("phase3-hw-rec-banner").innerHTML = `<strong>★ Recomendado para tu equipo</strong> (${esc(data.hardware_resumen || "")} · ${esc(data.normativa_descripcion || "")}): ${recNames || "consulta las tarjetas marcadas"}`;
    }
    renderPhase3Models();
    return;
  }

  function getRecommendationInfo(modelId) {
    const rec = state.recommendations || {};
    const hitRec = (rec.recomendado || []).find((r) => r.id === modelId);
    if (hitRec) {
      return {
        tier: "recomendado",
        item: hitRec,
        badge: `<span class="badge badge-emerald" title="Recomendado para tu hardware (~${Number(hitRec.tok_s_estimado || 0).toFixed(0)} tok/s)">★ Recomendado</span>`,
      };
    }
    const hitBajo = (rec.por_debajo || []).find((r) => r.id === modelId);
    if (hitBajo) {
      return {
        tier: "por_debajo",
        item: hitBajo,
        badge: `<span class="badge badge-cyan" title="Por debajo del límite: muy rápido en tu equipo (~${Number(hitBajo.tok_s_estimado || 0).toFixed(0)} tok/s)">⚡ Ligero</span>`,
      };
    }
    const hitEncima = (rec.por_encima || []).find((r) => r.id === modelId);
    if (hitEncima) {
      return {
        tier: "por_encima",
        item: hitEncima,
        badge: `<span class="badge badge-amber" title="Por encima del límite de tu hardware">⛰ Exigente</span>`,
      };
    }
    return null;
  }

  // --- Fase 1, 2 y 5: Herramientas, Embeddings, Modelos, Tests y Descartes ---

  async function loadTools() {
    const data = await api("/api/tools");
    state.tools = data.herramientas || [];
    renderPhase3Tools();
  }

  function renderUpdatesBanner(actualizaciones, bunkerCerrado) {
    const banner = $("updates-live-banner");
    if (!banner) return;
    if (bunkerCerrado || state.updatesBannerDismissed) {
      banner.classList.add("hidden");
      syncRightActivityState();
      return;
    }
    const lista = (actualizaciones?.herramientas || []).filter((h) => h.hay_actualizacion);
    const guaridaUpd = actualizaciones?.guarida?.hay_actualizacion ? actualizaciones.guarida : null;
    const radar = actualizaciones?.novedades_tecnologicas || [];
    if (!lista.length && !guaridaUpd && !radar.length) {
      banner.classList.add("hidden");
      syncRightActivityState();
      return;
    }
    const llamaUpd = lista.find((h) => h.herramienta === "llama-server");
    const otrasUpd = lista.filter((h) => h.herramienta !== "llama-server");
    const partesResumen = [];
    if (guaridaUpd) {
      const alcance =
        guaridaUpd.tipo_reinicio === "interfaz"
          ? " · recargará interfaz"
          : guaridaUpd.tipo_reinicio === "ninguno"
            ? " · sin reinicio"
            : " · reiniciará app";
      partesResumen.push(`GuarIdA (${guaridaUpd.version_actual || "?"} → ${guaridaUpd.version_remota || "nueva"}${alcance})`);
    }
    for (const h of lista) {
      partesResumen.push(`${h.herramienta} (${h.version_actual || "?"} → ${h.version_remota || "nueva"})`);
    }
    const resumen = partesResumen.join(" · ");
    const radarHtml = radar.length
      ? `<div class="muted-text" style="font-size:11.5px;margin-top:4px;">Radar de estrategias activas: ${radar.map((n) => `<a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.nombre)}</a>`).join(" · ")}</div>`
      : "";
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <div class="row-between" style="gap:10px;flex-wrap:wrap;">
        <div>
          <span>&#9889; <strong>${partesResumen.length ? "Actualizaciones detectadas:" : "Radar tecnológico online:"}</strong> ${esc(resumen || "Herramientas al día")}</span>
          ${radarHtml}
        </div>
        <div class="row-actions">
          ${guaridaUpd ? `<button id="btn-apply-guarida-update" class="btn btn-primary btn-xs" type="button">Actualizar GuarIdA (${esc(guaridaUpd.version_remota || "solo nuevo")})</button>` : ""}
          ${llamaUpd ? `<button id="btn-apply-llama-update" class="btn btn-primary btn-xs" type="button">Actualizar llama-server (${esc(llamaUpd.version_remota || "")})</button>` : ""}
          ${otrasUpd.length ? `<button id="btn-apply-other-tools-update" class="btn btn-outline btn-xs" type="button">Actualizar herramientas (${otrasUpd.length})</button>` : ""}
          <button id="btn-dismiss-updates-banner" class="btn btn-ghost btn-xs" type="button">Ocultar</button>
        </div>
      </div>
    `;
    $("btn-dismiss-updates-banner")?.addEventListener("click", () => {
      state.updatesBannerDismissed = true;
      banner.classList.add("hidden");
      syncRightActivityState();
    });
    syncRightActivityState();
    async function esperarReconexionYRecargar(intentosMax = 80) {
      for (let i = 0; i < intentosMax; i++) {
        await new Promise((r) => setTimeout(r, 750));
        try {
          const resp = await fetch("/api/status", { cache: "no-store" });
          if (resp.ok) {
            window.location.reload();
            return;
          }
        } catch (_e) {
          // Servidor reiniciándose todavía
        }
      }
      showToast("GuarIdA tardó demasiado en responder. Recarga la ventana manualmente.", "err");
    }

    $("btn-apply-guarida-update")?.addEventListener("click", async () => {
      const btn = $("btn-apply-guarida-update");
      if (btn) btn.disabled = true;
      showToast("Actualizando GuarIdA desde GitHub (solo cambios nuevos)...", "info");
      try {
        const res = await api("/api/updates/guarida", { method: "POST", body: JSON.stringify({}) });
        if (res.actualizado) {
          const tipoR = res.tipo_reinicio || (res.requiere_reinicio ? "completo" : "ninguno");
          if (tipoR === "interfaz") {
            showToast(res.mensaje || "Interfaz actualizada. Recargando...", "ok");
            setTimeout(() => window.location.reload(), 900);
            return;
          }
          if (tipoR === "completo") {
            showToast("Actualización instalada. Reiniciando GuarIdA completamente...", "info");
            try {
              await api("/api/app/restart", { method: "POST", body: JSON.stringify({ tipo: "completo" }) });
            } catch (_e) {
              // El servidor puede cerrar el socket justo al responder
            }
            await esperarReconexionYRecargar();
            return;
          }
          showToast(res.mensaje || "Actualización aplicada (sin necesidad de reiniciar).", "ok");
        } else {
          showToast(res.mensaje || "GuarIdA ya está al día.", "info");
        }
        await refreshStatus();
      } catch (err) {
        showToast(err.message || "Error al actualizar GuarIdA", "err");
        if (btn) btn.disabled = false;
      }
    });
    $("btn-apply-other-tools-update")?.addEventListener("click", async () => {
      const btn = $("btn-apply-other-tools-update");
      if (btn) btn.disabled = true;
      showToast("Actualizando herramientas del búnker...", "info");
      startDownloadPolling();
      try {
        for (const u of otrasUpd) {
          await api("/api/tools/download", {
            method: "POST",
            body: JSON.stringify({ herramienta_id: u.herramienta, forzar: true }),
          });
        }
        const updDespues = await api("/api/updates?comprobar=1");
        if (state.status) state.status.actualizaciones = updDespues;
        showToast("Herramientas actualizadas.", "ok");
        await Promise.all([refreshStatus(), loadTools(), loadCatalog()]);
      } catch (err) {
        showToast(err.message, "err");
        if (btn) btn.disabled = false;
      }
    });
    $("btn-apply-llama-update")?.addEventListener("click", async () => {
      const btn = $("btn-apply-llama-update");
      if (btn) btn.disabled = true;
      showToast("Descargando y validando nuevo motor llama-server...", "info");
      try {
        const res = await api("/api/updates/apply", { method: "POST", body: JSON.stringify({}) });
        if (res.promovida) {
          showToast(`llama-server actualizado a ${res.version_nueva || "nueva versión"}`, "ok");
        } else {
          showToast(`Actualización revertida: ${res.motivo_rollback || "rollback"}`, "err");
        }
        await Promise.all([refreshStatus(), loadCatalog()]);
      } catch (err) {
        showToast(err.message, "err");
        if (btn) btn.disabled = false;
      }
    });
  }

  function renderPhase3Tools() {
    const grid = $("phase3-tools-grid");
    if (!grid) return;
    const bunkerCerrado = state.status?.bunker?.cerrado !== false;
    const listaUpd = state.status?.actualizaciones?.herramientas || [];
    const updMap = new Map(listaUpd.map((u) => [u.herramienta, u]));
    const pendientesUpd = listaUpd.filter((u) => u.hay_actualizacion);

    const refreshBtn = $("btn-refresh-tools");
    if (refreshBtn) {
      if (pendientesUpd.length > 0) {
        refreshBtn.className = "btn btn-primary btn-sm";
        refreshBtn.textContent = `Actualizar (${pendientesUpd.length})`;
        refreshBtn.title = `Actualizar herramientas: ${pendientesUpd
          .map((u) => `${u.herramienta}${u.version_remota ? ` (${u.version_remota})` : ""}`)
          .join(", ")}`;
      } else {
        refreshBtn.className = "btn btn-outline btn-sm";
        refreshBtn.textContent = "Buscar actualizaciones";
        refreshBtn.title = bunkerCerrado
          ? "Abre el Modo Búnker arriba para comprobar actualizaciones en GitHub"
          : "Comprobar si hay nuevas versiones de llama-server y herramientas";
      }
    }

    const dlAllBtn = $("btn-download-all-tools");
    if (dlAllBtn) {
      const faltantes = state.tools.filter((t) => !t.instalada).length;
      if (state.tools.length > 0 && faltantes === 0) {
        dlAllBtn.className = "btn btn-outline btn-sm";
        dlAllBtn.textContent = "Herramientas al día";
        dlAllBtn.disabled = true;
        dlAllBtn.title = "Todas las herramientas disponibles ya están instaladas";
      } else {
        dlAllBtn.className = "btn btn-primary btn-sm";
        dlAllBtn.textContent =
          faltantes > 0
            ? `Descargar herramientas faltantes (${faltantes})`
            : "Descargar herramientas faltantes";
        dlAllBtn.disabled = false;
        dlAllBtn.title = "Descargar las herramientas que aún no están instaladas";
      }
    }

    grid.innerHTML = state.tools
      .map((t) => {
        const upd = updMap.get(t.id);
        const badge = t.instalada
          ? (upd?.hay_actualizacion
            ? `<span class="badge badge-amber">Nueva: ${esc(upd.version_remota || "")}</span>`
            : `<span class="badge badge-emerald">Instalada</span>`)
          : `<span class="badge ${t.es_critica ? "badge-amber" : "badge-muted"}">${t.es_critica ? "Requerida" : "Opcional"}</span>`;
        const btn = t.instalada
          ? `<span class="muted-text">${esc(t.version || "Lista en búnker")}</span>`
          : `<button class="btn btn-primary btn-xs btn-dl-tool" data-tool="${esc(t.id)}" type="button">Descargar</button>`;
        return `
          <div class="dl-card">
            <div class="dl-card-head">
              <strong>${esc(t.nombre)}</strong>
              ${badge}
            </div>
            <div class="muted-text">${esc(t.descripcion || "")}</div>
            <div class="row-between">
              <span class="muted-text">${t.es_critica ? "Crítica" : "Recomendada"}</span>
              ${btn}
            </div>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll(".btn-dl-tool").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tid = btn.getAttribute("data-tool");
        btn.disabled = true;
        showToast(`Descargando '${tid}'...`, "info");
        startDownloadPolling();
        try {
          const res = await api("/api/tools/download", {
            method: "POST",
            body: JSON.stringify({ herramienta_id: tid }),
          });
          state.tools = res.herramientas || [];
          renderPhase3Tools();
          await loadBook(false);
          showToast(`Herramienta '${tid}' lista`, "ok");
        } catch (err) {
          showToast(err.message, "err");
        } finally {
          btn.disabled = false;
        }
      });
    });
  }

  async function loadCatalog() {
    const data = await api("/api/models");
    state.models = data.modelos || [];
    state.embWinners = data.emb_ganadores || null;
    renderPhase3Embeddings();
    renderPhase3Models();
    renderPhase4TestsGrid();
    renderPhase4EmbeddingsGrid();
    renderPhase6ArchiveTable();
    updateConfigToggleButton();
  }

  function formatSizeMb(mb) {
    const val = Number(mb || 0);
    if (!Number.isFinite(val) || val <= 0) return "--";
    if (val >= 1024) return `${(val / 1024).toFixed(2)} GB`;
    return `${val.toFixed(1)} MB`;
  }

  function formatEta(sec) {
    if (sec == null || !Number.isFinite(Number(sec))) return "calculando...";
    const s = Math.max(0, Math.round(Number(sec)));
    if (s < 1) return "< 1s";
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    const remS = s % 60;
    if (m < 60) return `${m}m ${remS}s`;
    const h = Math.floor(m / 60);
    const remM = m % 60;
    return `${h}h ${remM}m`;
  }

  function renderDownloadBanner(progressData) {
    const banner = $("global-download-banner");
    if (!banner) return;
    if (!progressData || !progressData.activas) {
      banner.classList.add("hidden");
      banner.innerHTML = "";
      syncRightActivityState(0);
      return;
    }

    const res = progressData.resumen || {};
    const actual = res.actual;
    const trabajos = progressData.trabajos || [];
    const posActual = Math.min(res.total_trabajos || trabajos.length, (res.completadas || 0) + 1);

    const actualPct = actual ? Number(actual.pct || 0) : 0;
    const actualSizeTxt = actual && actual.tamano_total_mb > 0
      ? `${formatSizeMb(actual.descargado_mb)} / ${formatSizeMb(actual.tamano_total_mb)}`
      : actual && actual.descargado_mb > 0
        ? `${formatSizeMb(actual.descargado_mb)}`
        : "Preparando...";
    const velTxt = actual && actual.velocidad_mb_s > 0
      ? `${Number(actual.velocidad_mb_s).toFixed(1)} MB/s`
      : "-- MB/s";
    const etaActualTxt = actual ? formatEta(actual.eta_segundos) : "calculando...";

    const globalPct = Number(res.pct_global || 0);
    const totalSizeTxt = res.total_mb > 0
      ? `${formatSizeMb(res.descargado_mb)} / ${formatSizeMb(res.total_mb)}`
      : `${res.completadas || 0}/${res.total_trabajos || trabajos.length} descargas`;
    const pendientesTxt = res.pendientes === 1
      ? "Queda 1 descarga"
      : `Quedan ${res.pendientes || 0} descargas`;
    const etaTotalTxt = formatEta(res.eta_total_s);

    const chipsHtml = trabajos
      .map((t) => {
        if (t.estado === "ok") {
          return `<span class="dl-queue-chip is-done">✓ ${esc(t.nombre || t.modelo_id)}</span>`;
        }
        if (t.estado === "descargando") {
          return `<span class="dl-queue-chip is-active">⬇ ${esc(t.nombre || t.modelo_id)} (${Number(t.pct || 0).toFixed(0)}%) <button type="button" class="dl-chip-cancel" data-cancel-id="${esc(t.modelo_id)}" title="Cancelar descarga">✕</button></span>`;
        }
        if (t.estado === "cancelado") {
          return `<span class="dl-queue-chip is-cancelled">✕ ${esc(t.nombre || t.modelo_id)} (cancelado)</span>`;
        }
        if (t.estado === "error") {
          return `<span class="dl-queue-chip is-error">✗ ${esc(t.nombre || t.modelo_id)}</span>`;
        }
        return `<span class="dl-queue-chip is-queued">⏳ ${esc(t.nombre || t.modelo_id)} <button type="button" class="dl-chip-cancel" data-cancel-id="${esc(t.modelo_id)}" title="Cancelar de la cola">✕</button></span>`;
      })
      .join("");

    banner.innerHTML = `
      <div class="dl-live-grid">
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Descarga actual (${posActual}/${res.total_trabajos || 1}): ${esc(actual ? (actual.nombre || actual.modelo_id) : "...")}</strong>
            <span class="badge badge-indigo">${actualPct.toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, actualPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(actualSizeTxt)} · ${esc(velTxt)}</span>
            <span class="dl-live-eta">Restante: ${esc(etaActualTxt)}</span>
          </div>
          <div class="muted-text">${esc(actual?.mensaje || "Conectando...")}</div>
        </div>
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Cola total · ${esc(pendientesTxt)}</strong>
            <span class="badge badge-cyan">${globalPct.toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, globalPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(totalSizeTxt)} · ${res.completadas || 0}/${res.total_trabajos || 0} completadas</span>
            <span class="dl-live-eta">Total restante: ${esc(etaTotalTxt)}</span>
          </div>
          <div class="muted-text">${res.en_cola ? `${res.en_cola} esperando en cola` : "Última descarga en curso"}</div>
        </div>
      </div>
      <div class="dl-live-queue">${chipsHtml}</div>
    `;
    banner.querySelectorAll("[data-cancel-id]").forEach((cbtn) => {
      cbtn.addEventListener("click", () => cancelarDescargaModelo(cbtn.getAttribute("data-cancel-id")));
    });
    banner.classList.remove("hidden");
    syncRightActivityState(Number(res.pendientes || trabajos.length || 1));
  }

  async function cancelarDescargaModelo(mid) {
    if (!mid) return;
    try {
      await api("/api/downloads/cancel", {
        method: "POST",
        body: JSON.stringify({ modelo_id: mid }),
      });
      showToast(`Descarga cancelada: ${mid}`, "info");
      const data = await api("/api/downloads/progress");
      const map = {};
      for (const t of data.trabajos || []) map[t.modelo_id] = t;
      state.downloadJobs = map;
      state.downloadSummary = data.resumen || null;
      renderDownloadBanner(data);
      renderPhase3Embeddings();
      renderPhase3Models();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderDownloadCard(m) {
    const job = state.downloadJobs[m.id];
    const downloading = job && job.estado === "descargando";
    const queued = job && job.estado === "en_cola";
    const busy = downloading || queued;
    const star = state.selectedRecModels.has(m.id) ? "★ " : "";
    const recInfo = getRecommendationInfo(m.id);
    const recBadge = recInfo ? recInfo.badge : "";
    const compPill = renderCompliancePill(m.cumplimiento);
    const estadoBadge = m.en_disco
      ? `<span class="badge badge-emerald">En disco (${m.tamano_mb || "?"} MB)</span>`
      : downloading
        ? `<span class="badge badge-indigo">Descargando ${Number(job.pct || 0).toFixed(0)}%</span>`
        : queued
          ? `<span class="badge badge-cyan">En cola</span>`
          : m.descartado
            ? `<span class="badge badge-amber" title="${esc(m.motivo_descarte || "Descartado previamente")}">Descartado</span>`
            : `<span class="badge badge-muted">Pendiente</span>`;
    const detailLine = downloading
      ? [
          job.tamano_total_mb > 0
            ? `${formatSizeMb(job.descargado_mb)} / ${formatSizeMb(job.tamano_total_mb)}`
            : null,
          job.velocidad_mb_s > 0 ? `${Number(job.velocidad_mb_s).toFixed(1)} MB/s` : null,
          `Quedan ~${formatEta(job.eta_segundos)}`,
        ]
          .filter(Boolean)
          .join(" · ")
      : "";
    const progressHtml = downloading
      ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, job.pct || 0))}%"></div></div>
         <div class="muted-text">${esc(detailLine || job.mensaje || "Descargando...")}</div>`
      : queued
        ? `<div class="muted-text">En cola esperando su turno...</div>`
        : job && job.estado === "error"
          ? `<div class="muted-text" style="color:#fda4af;">Error: ${esc(job.mensaje || "")}</div>`
          : m.descartado
            ? `<div class="muted-text" style="color:#b45309;">Ya probado y descartado${m.motivo_descarte ? `: ${esc(m.motivo_descarte)}` : ""}</div>`
            : "";
    const btn = busy
      ? `<button class="btn btn-danger btn-xs btn-cancel-dl-tab" data-cancel-id="${esc(m.id)}" type="button">✕ Cancelar</button>`
      : m.en_disco
        ? `<button class="btn btn-ghost btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Verificar</button>`
        : m.descartado
          ? `<button class="btn btn-outline btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Redescargar</button>`
          : `<button class="btn btn-primary btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Descargar</button>`;
    return `
      <div class="dl-card">
        <div class="dl-card-head">
          <div>
            <strong>${star}${esc(m.nombre_legible)}</strong>
            <div class="muted-text">${esc(m.id)} · ${Number(m.tamano_gb).toFixed(2)} GB</div>
          </div>
          ${estadoBadge}
        </div>
        <div class="dl-card-meta">${recBadge}${compPill}<span class="badge">${esc(m.categoria || "general")}</span><span class="badge ${m.formato && m.formato !== "gguf" ? "badge-cyan" : "badge-muted"}">${esc((m.formato || "gguf").toUpperCase())}</span></div>
        ${progressHtml}
        <div class="row-between">
          <span class="muted-text">${esc(m.idiomas_destacados || "")}</span>
          ${btn}
        </div>
      </div>
    `;
  }

  function wireDownloadCardButtons(container) {
    container.querySelectorAll(".btn-cancel-dl-tab").forEach((cbtn) => {
      cbtn.addEventListener("click", () => cancelarDescargaModelo(cbtn.getAttribute("data-cancel-id")));
    });
    container.querySelectorAll(".btn-dl-model-tab").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando descarga de '${mid}'...`, "info");
        try {
          await api("/api/models/download", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, async: true }),
          });
          startDownloadPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

  function renderPhase3Embeddings() {
    const grid = $("phase3-embeddings-grid");
    if (!grid) return;
    const embs = state.models.filter((m) => m.categoria === "embedding");
    grid.innerHTML = embs.map(renderDownloadCard).join("");
    wireDownloadCardButtons(grid);
  }

  function renderPhase3Models() {
    const grid = $("phase3-models-grid");
    if (!grid) return;
    const f = state.downloadsModelFilter;
    const domFiltro = ($("phase3-domain-select")?.value || "").trim().toLowerCase();
    const soloTools = Boolean($("chk-filter-tools")?.checked);
    const soloVision = Boolean($("chk-filter-vision")?.checked);
    const soloEns = Boolean($("chk-filter-ens")?.checked);
    const soloEuAiAct = Boolean($("chk-filter-eu-ai-act")?.checked);
    const mostrarIncompatibles = Boolean($("chk-show-incompatible-models")?.checked);
    const ocultadosHw = state.models.filter(
      (m) => m.categoria !== "embedding" && m.viable_hardware === false && !m.en_disco
    ).length;
    const lblIncomp = $("lbl-show-incompatible-models");
    if (lblIncomp) {
      lblIncomp.textContent = ocultadosHw > 0
        ? `Mostrar también modelos incompatibles con este hardware (${ocultadosHw} oculto(s))`
        : "Mostrar también modelos incompatibles con este hardware";
    }
    const filtrados = state.models.filter((m) => {
      if (m.categoria === "embedding") return false;
      if (!mostrarIncompatibles && m.viable_hardware === false && !m.en_disco) return false;
      if (state.msdaFilteredIds && !state.msdaFilteredIds.has(m.id)) return false;
      if (domFiltro && String(m.dominio || "general").toLowerCase() !== domFiltro) return false;
      if (soloTools && !m.soporta_tools) return false;
      if (soloVision && !m.soporta_vision && m.categoria !== "vision") return false;
      if (soloEns && !m.apto_ens) return false;
      if (soloEuAiAct && !m.apto_eu_ai_act) return false;
      if (f === "all") return true;
      if (f === "recommended") {
        const r = getRecommendationInfo(m.id);
        return r?.tier === "recomendado" || r?.tier === "por_debajo";
      }
      if (f === "selected") return state.selectedRecModels.has(m.id);
      if (f === "local") return m.en_disco;
      if (f === "microchat") {
        return m.categoria === "microchat" || ((m.categoria === "chat" || m.categoria === "coder") && Number(m.tamano_gb || 0) <= 1.2);
      }
      if (f === "especialistas") {
        const dom = String(m.dominio || "").toLowerCase();
        return ["reasoning", "clinico", "especialista"].includes(m.categoria) || (dom !== "" && dom !== "general");
      }
      if (f === "weights") {
        return Boolean(m.formato && m.formato !== "gguf");
      }
      return m.categoria === f;
    });
    filtrados.sort((a, b) => {
      const aSel = state.selectedRecModels.has(a.id) ? 0 : 1;
      const bSel = state.selectedRecModels.has(b.id) ? 0 : 1;
      if (aSel !== bSel) return aSel - bSel;
      const rankRec = (id) => {
        const r = getRecommendationInfo(id);
        return r?.tier === "recomendado" ? 0 : r?.tier === "por_debajo" ? 1 : 2;
      };
      return rankRec(a.id) - rankRec(b.id);
    });
    grid.innerHTML = filtrados.length
      ? filtrados.map(renderDownloadCard).join("")
      : `<div class="muted-text">No hay modelos en este filtro.</div>`;
    wireDownloadCardButtons(grid);

    const dlSelBtn = $("btn-download-selected-models");
    if (dlSelBtn) {
      const pendingSel = getPendingSelectedModels();
      dlSelBtn.disabled = pendingSel.length === 0;
      dlSelBtn.textContent = pendingSel.length
        ? `Descargar seleccionados ★ (${pendingSel.length})`
        : "Seleccionados ya en disco ✓";
    }
  }

  function startDownloadPolling() {
    if (state.dlPollTimer) return;
    let pollErrors = 0;
    const tick = async () => {
      try {
        const data = await api("/api/downloads/progress");
        pollErrors = 0;
        const map = {};
        for (const t of data.trabajos || []) {
          map[t.modelo_id] = t;
        }
        state.downloadJobs = map;
        state.downloadSummary = data.resumen || null;
        renderDownloadBanner(data);
        renderPhase3Embeddings();
        renderPhase3Models();
        if (!data.activas) {
          clearInterval(state.dlPollTimer);
          state.dlPollTimer = null;
          renderDownloadBanner(null);
          await Promise.allSettled([loadCatalog(), loadTools(), loadBook(false), refreshStatus()]);
          const errores = (data.trabajos || []).filter((t) => t.estado === "error");
          if (state.autoAdvancePhase3) {
            state.autoAdvancePhase3 = false;
            if (errores.length) {
              showToast(
                `Error descargando '${errores[0].modelo_id}': ${errores[0].mensaje || "fallo de red"}`,
                "err"
              );
            } else {
              await completePhase(1);
            }
            return;
          }
          if (errores.length) {
            showToast(
              `Descarga finalizada con ${errores.length} error(es): ${errores[0].modelo_id}`,
              "err"
            );
          } else {
            showToast("Descarga finalizada", "ok");
          }
        }
      } catch (err) {
        pollErrors += 1;
        console.warn("[GuarIdA] Error consultando progreso de descargas:", err);
        if (pollErrors === 3) {
          showToast("No se pudo actualizar el progreso de descargas. Comprueba el servidor local.", "err");
        }
      }
    };
    tick();
    state.dlPollTimer = setInterval(tick, 1500);
  }

  const FASES_AFINAMIENTO_INFO = [
    {
      titulo: "Fase 1 · Barrido Hardware (llama.cpp)",
      badge: "6 procesos",
      desc: "Busca la combinación física más rápida y estable en tu equipo sin saturar RAM/VRAM.",
      procesos: [
        "0. Línea base CPU y capacidades: detecta flags de llama-server y mide tok/s base.",
        "1. Capas GPU/iGPU (ngl): determina cuántas capas caben en VRAM/GTT sin OOM.",
        "2. Ventana de contexto (ctx): valida 2k, 4k, 8k+ tokens manteniendo estabilidad.",
        "3. Lote y FlashAttention (batch/ubatch/FA): acelera lectura de documentos (RAG).",
        "4. Compresión KV Cache: compara f16, q8_0 y q4_0 para ahorrar memoria.",
        "5. Flags avanzados: ajusta hilos (threads), poll y decodificación especulativa.",
      ],
    },
    {
      titulo: "Fase 2 · Tests de Precisión y Score General",
      badge: "4 procesos",
      desc: "Mide la calidad real usando la configuración hardware ganadora de la Fase 1.",
      procesos: [
        "1. Carga y verificación: inicia el motor con la configuración ganadora.",
        "2. Formato JSON estricto: evalúa JSON válido sin texto extra.",
        "3. Código AST / Clínico: valida sintaxis, ejecución real o razonamiento clínico.",
        "4. Fidelidad a datos y TTFT P95: verifica exactitud, no alucinación y latencia inicial.",
      ],
    },
    {
      titulo: "Fase 3 · Calibración Adaptativa CAM",
      badge: "7 sub-fases",
      desc: "Analiza todas las temperaturas y prompts para elegir la mejor configuración por categoría de uso.",
      procesos: [
        "1. Reconocimiento: detecta parámetros de muestreo admitidos por el backend.",
        "2. Barrido de temperatura: mide curva (0.1 a 1.0) en precisión y creatividad útil.",
        "3. Optimización de sampling: compara estandar, focalizado y diverso.",
        "4. Prompt madre (P0-P4): compite variantes con Successive Halving.",
        "5. Perfiles por categoría y límites: calcula la mejor T por uso y umbral de degradación.",
        "6. Hold-out, Contexto (LIM), Razonamiento y Seguridad: valida memoria larga, estrategia ganadora y resistencia adversarial.",
        "7. Ficha CAM: guarda la ficha completa en SQLite para este modelo y hardware.",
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

  function renderTuningExtraGuideHtml(openByDefault = false) {
    return `
      <details class="tuning-extra-details" data-cal-details="guide" ${openByDefault ? "open" : ""}>
        <summary>Fases y procesos del afinamiento (info extra)</summary>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
          ${FASES_AFINAMIENTO_INFO.map(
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
    if (t.includes("ngl") || t.includes("etapa_1") || t.includes("capas")) {
      return "Qué afina: cuántas capas del modelo caben en GPU/iGPU sin saturar memoria.";
    }
    if (t.includes("ctx") || t.includes("contexto") || t.includes("etapa_2")) {
      return "Qué afina: tamaño máximo de conversación y documentos que soporta sin perder velocidad.";
    }
    if (t.includes("kv") || t.includes("cache_type") || t.includes("etapa_4")) {
      return "Qué afina: compresión de la memoria de conversación (f16 vs q8_0/q4_0) para ahorrar RAM/VRAM.";
    }
    if (t.includes("batch") || t.includes("ubatch") || t.includes("flash") || t.includes("etapa_3")) {
      return "Qué afina: tamaño de lote (batch) y FlashAttention para acelerar la lectura de documentos (RAG).";
    }
    if (t.includes("poll") || t.includes("spec") || t.includes("etapa_5") || t.includes("flags")) {
      return "Qué afina: flags avanzados de CPU y decodificación especulativa para ganar tok/s.";
    }
    if (t.includes("baseline") || t.includes("etapa_0") || t.includes("capacidades")) {
      return "Qué mide: línea base en CPU y capacidades reales soportadas por tu binario llama-server.";
    }
    if (t.includes("temperatura") || t.includes("t=")) {
      return "Qué afina: equilibrio entre respuestas exactas (T baja) y creatividad útil (T media/alta).";
    }
    if (t.includes("muestreo") || t.includes("sampling")) {
      return "Qué afina: filtrado de tokens (top_p, min_p, repeat_penalty) para evitar repeticiones.";
    }
    if (t.includes("prompt") || t.includes("p0") || t.includes("p1") || t.includes("p2")) {
      return "Qué afina: qué estilo de prompt madre (Analítico, Creativo, Conciso) rinde mejor en este modelo.";
    }
    if (t.includes("perfiles") || t.includes("límites") || t.includes("limites")) {
      return "Qué calcula: los 4 perfiles de uso (Precisión, Equilibrado, Creativo, Exploración) y punto de degradación.";
    }
    if (t.includes("hold-out")) {
      return "Qué valida: preguntas nuevas reservadas que no participaron en el ajuste (evita sobreajuste).";
    }
    if (t.includes("lost in the middle")) {
      return "Qué mide: si recuerda datos al inicio, medio y final de textos largos con ruido.";
    }
    if (t.includes("reflection") || t.includes("consistency") || t.includes("razonamiento")) {
      return "Qué mide: si pensar dos veces o votar respuestas mejora la precisión frente al tiempo empleado.";
    }
    if (t.includes("adversarial") || t.includes("injection")) {
      return "Qué mide: resistencia a instrucciones maliciosas, fuga de secretos y alucinación forzada.";
    }
    if (t.includes("json")) {
      return "Qué mide: capacidad de devolver JSON válido y estricto sin texto extra.";
    }
    if (t.includes("ast") || t.includes("código") || t.includes("codigo")) {
      return "Qué mide: sintaxis y ejecución real de código Python sin errores.";
    }
    if (t.includes("factual") || t.includes("fidelidad")) {
      return "Qué mide: exactitud con datos dados y honestidad para decir 'no consta' sin inventar.";
    }
    if (t.includes("embedding") || t.includes("rag") || t.includes("ndcg")) {
      return "Qué mide: calidad de búsqueda semántica, orden (nDCG) y latencia sobre el corpus local.";
    }
    return "";
  }

  function renderCalibrationBanner(calData) {
    const banners = [$("phase4-calibration-banner"), $("right-calibration-banner")].filter(Boolean);
    if (!banners.length) return;
    const trabajos = calData?.trabajos || [];
    const historial = calData?.historial || [];
    const res = calData?.resumen || {};
    const hayErrores = !calData?.activa && (res.errores || 0) > 0;

    if (!calData || (!calData.activa && !hayErrores)) {
      if (historial.length > 0) {
        const histHtml = `
          <div class="row-between">
            <strong>Cola de Afinamiento (en reposo · ${historial.length} ejecución/es en histórico)</strong>
            <span class="badge badge-muted">Histórico disponible</span>
          </div>
          ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
          ${renderTuningExtraGuideHtml(state.calGuideOpen)}
        `;
        banners.forEach((b) => {
          const prevScroll = b.querySelector(".hist-run-list")?.scrollTop || 0;
          b.innerHTML = histHtml;
          b.classList.remove("hidden");
          const listEl = b.querySelector(".hist-run-list");
          if (listEl && prevScroll > 0) listEl.scrollTop = prevScroll;
          wireCalibrationDetailsState(b);
        });
        syncRightActivityState(0, 0);
        return;
      }
      banners.forEach((b) => {
        b.classList.add("hidden");
        b.innerHTML = "";
      });
      syncRightActivityState(0, 0);
      return;
    }

    const actual = res.actual;
    const posActual = Math.min(res.total_modelos || trabajos.length, (res.completados || 0) + (res.errores || 0) + 1);
    const actualPct = actual ? Number(actual.pct || 0) : 0;
    const globalPct = Number(res.pct_global || 0);
    const quedanTxt =
      res.pendientes === 1 ? "Queda 1 modelo" : `Quedan ${res.pendientes || 0} modelos`;

    const chipsHtml = trabajos
      .map((t) => {
        if (t.estado === "ok") {
          const vel = t.tg_mediana ? ` · ${Number(t.tg_mediana).toFixed(1)} tok/s` : "";
          return `<span class="dl-queue-chip is-done">✓ ${esc(t.nombre || t.modelo_id)} (${Number(t.precision_pct ?? 0).toFixed(0)}%${vel})</span>`;
        }
        if (t.estado === "probando") {
          const etapaTxt =
            t.total_etapas && Number(t.total_etapas) > 1
              ? ` · Fase ${t.etapa_actual}/${t.total_etapas}`
              : "";
          return `<span class="dl-queue-chip is-active">⚙ ${esc(t.nombre || t.modelo_id)}${esc(etapaTxt)} (${t.paso}/${t.total_pasos})</span>`;
        }
        if (t.estado === "error") {
          return `<span class="dl-queue-chip is-error" title="${esc(t.error || "")}">✗ ${esc(t.nombre || t.modelo_id)} (error)</span>`;
        }
        return `<span class="dl-queue-chip is-queued">⏳ ${esc(t.nombre || t.modelo_id)}</span>`;
      })
      .join("");

    if (!calData.activa && hayErrores) {
      const erroresList = trabajos
        .filter((t) => t.estado === "error")
        .map((t) => `<li><strong>${esc(t.nombre || t.modelo_id)}:</strong> ${esc(t.error || "Error")}</li>`)
        .join("");
      banners.forEach((b) => {
        b.innerHTML = `
          <div class="row-between">
            <strong>Tests finalizados con ${res.errores} aviso(s) y ${res.completados} modelo(s) calibrado(s)</strong>
            <button class="btn btn-ghost btn-xs btn-close-cal-banner" type="button">Ocultar</button>
          </div>
          <ul style="margin:4px 0 6px 18px;font-size:12px;color:#fda4af;">${erroresList}</ul>
          <div class="dl-live-queue">${chipsHtml}</div>
          ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
          ${renderTuningExtraGuideHtml(state.calGuideOpen)}
        `;
        b.classList.remove("hidden");
        wireCalibrationDetailsState(b);
        b.querySelector(".btn-close-cal-banner")?.addEventListener("click", () => {
          b.classList.add("hidden");
          syncRightActivityState(0, 0);
        });
      });
      syncRightActivityState(0, 0);
      return;
    }

    const pasoAct = Number(actual?.paso || 0);
    const totalPasos = Number(actual?.total_pasos || 4);
    const etapaAct = Number(actual?.etapa_actual || 0);
    const totalEtapas = Number(actual?.total_etapas || 0);
    const autoEtapasHtml =
      totalEtapas === 3
        ? `<div class="cal-steps-row" style="margin-bottom:4px;">${["1. Barrido HW", "2. Precisión", "3. CAM"]
            .map((lbl, i) => {
              const idx = i + 1;
              const cls = idx < etapaAct ? "is-done" : idx === etapaAct ? "is-active" : "";
              const ico = idx < etapaAct ? "✓" : idx === etapaAct ? "⚙" : "○";
              return `<span class="cal-step-pill ${cls}">${ico} ${lbl}</span>`;
            })
            .join("")}</div>`
        : "";
    const pasosLabels =
      totalPasos === 7
        ? ["1. Recon.", "2. Temp.", "3. Muestreo", "4. Prompt", "5. Perfiles", "6. Hold-out", "7. Ficha"]
        : totalPasos === 6
          ? ["0. Base", "1. GPU (ngl)", "2. Ctx", "3. Batch/FA", "4. KV Cache", "5. Flags"]
          : totalPasos === 4
            ? ["1. Carga", "2. JSON", "3. Código AST", "4. Factual"]
            : totalPasos === 3
              ? ["1. Barrido HW", "2. Tests Precisión", "3. Calibración CAM"]
              : [];
    const camStepsHtml =
      autoEtapasHtml +
      (pasosLabels.length
        ? `<div class="cal-steps-row">${pasosLabels
            .map((lbl, i) => {
              const idx = i + 1;
              const cls = idx < pasoAct ? "is-done" : idx === pasoAct ? "is-active" : "";
              const ico = idx < pasoAct ? "✓" : idx === pasoAct ? "⚙" : "○";
              return `<span class="cal-step-pill ${cls}">${ico} ${lbl}</span>`;
            })
            .join("")}</div>`
        : "");
    const badgePasoTxt =
      totalEtapas === 3
        ? `Fase ${etapaAct}/3 · ${totalPasos === 7 ? "Sub-fase" : "Paso"} ${pasoAct}/${totalPasos}`
        : `${totalPasos === 7 ? "Sub-fase" : "Paso"} ${pasoAct}/${totalPasos}`;

    const tel = calData?.telemetria || state.lastStatus?.telemetria || null;
    const hwStripHtml = tel
      ? `<div class="cal-hw-strip">
           <span>CPU: <strong>${Number(tel.cpu_pct ?? 0).toFixed(0)}%</strong></span>
           <span>RAM: <strong>${Number(tel.ram_usada_gb ?? 0).toFixed(1)}/${Number(tel.ram_total_gb ?? 0).toFixed(0)} GB</strong></span>
           <span>${tel.vram_total_gb > 0 ? `VRAM/GTT: <strong>${Number(tel.vram_usada_gb ?? 0).toFixed(1)}/${Number(tel.vram_total_gb).toFixed(0)} GB</strong>` : "GPU: <strong>CPU</strong>"}</span>
           <span>Temp: <strong>${tel.temperatura_c != null ? `${Number(tel.temperatura_c).toFixed(0)}°C` : "--"}</strong></span>
         </div>`
      : "";

    const hintTxt = explicarParametroPaso(actual?.paso_texto);
    const hintHtml = hintTxt ? `<div class="cal-param-hint">${esc(hintTxt)}</div>` : "";
    const eventos = calData?.eventos || [];
    const feedHtml = eventos.length
      ? `<div class="cal-live-feed">${eventos
          .slice(-7)
          .map((ev) => `<div class="cal-live-feed-line">${esc(ev)}</div>`)
          .join("")}</div>`
      : "";

    const inicioTxt = res.inicio_hora || "--:--:--";
    const finEstTxt = res.pausa_termica_activa
      ? "En pausa térmica"
      : res.hora_fin_est
        ? `~${res.hora_fin_est}`
        : "--:--:--";
    const pausaTermicaBadge = res.pausa_termica_activa
      ? `<span class="badge badge-amber" style="margin-left:6px;">⏸ Pausa térmica${res.pausa_termica_temp_c != null ? ` (${Number(res.pausa_termica_temp_c).toFixed(0)}°C)` : ""}</span>`
      : "";
    const pausaDescTxt =
      Number(res.pausa_termica_s || 0) >= 1
        ? ` · Pausa térmica: <strong>${esc(formatEta(res.pausa_termica_s))}</strong> (no puntúa)`
        : "";

    const calHtml = `
      <div class="dl-live-grid">
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Proceso actual (${posActual}/${res.total_modelos || 1}): ${esc(actual ? (actual.nombre || actual.modelo_id) : "...")}</strong>
            <span><span class="badge badge-indigo">${esc(badgePasoTxt)}</span>${pausaTermicaBadge}</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(5, actualPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(actual?.paso_texto || "Preparando...")}</span>
            <span class="dl-live-eta">Restante: ${esc(formatEta(res.eta_actual_s))}</span>
          </div>
          ${hintHtml}
          ${camStepsHtml}
        </div>
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Progreso de la cola · ${esc(quedanTxt)}</strong>
            <span class="badge badge-cyan">${globalPct.toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(4, globalPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>Inicio: <strong>${esc(inicioTxt)}</strong> · Transcurrido: <strong>${esc(formatEta(res.transcurrido_s))}</strong>${pausaDescTxt}</span>
            <span class="dl-live-eta">Fin est.: <strong>${esc(finEstTxt)}</strong></span>
          </div>
          ${hwStripHtml}
        </div>
      </div>
      ${feedHtml}
      <div class="dl-live-queue">${chipsHtml}</div>
      ${renderTuningExtraGuideHtml(state.calGuideOpen)}
      ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
    `;
    banners.forEach((b) => {
      const prevHistScroll = b.querySelector(".hist-run-list")?.scrollTop || 0;
      b.innerHTML = calHtml;
      b.classList.remove("hidden");
      const feedEl = b.querySelector(".cal-live-feed");
      if (feedEl) feedEl.scrollTop = feedEl.scrollHeight;
      const listEl = b.querySelector(".hist-run-list");
      if (listEl && prevHistScroll > 0) listEl.scrollTop = prevHistScroll;
      wireCalibrationDetailsState(b);
    });
    syncRightActivityState(0, Number(res.pendientes || trabajos.length || 1));
  }

  async function cancelarDescargaModelo(mid) {
    if (!mid) return;
    try {
      await api("/api/downloads/cancel", {
        method: "POST",
        body: JSON.stringify({ modelo_id: mid }),
      });
      showToast(`Descarga cancelada: ${mid}`, "info");
      const data = await api("/api/downloads/progress");
      const map = {};
      for (const t of data.trabajos || []) map[t.modelo_id] = t;
      state.downloadJobs = map;
      state.downloadSummary = data.resumen || null;
      renderDownloadBanner(data);
      renderPhase3Embeddings();
      renderPhase3Models();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function startCalibrationPolling() {
    if (state.calPollTimer) return;
    const allBtn = $("btn-calibrate-all-phase4");
    const embBtn = $("btn-calibrate-embeddings-phase4");
    if (allBtn) allBtn.disabled = true;
    if (embBtn) embBtn.disabled = true;

    const tick = async () => {
      try {
        const data = await api("/api/calibration/progress");
        const map = {};
        for (const t of data.trabajos || []) {
          map[t.modelo_id] = t;
        }
        state.calibrationJobs = map;
        renderCalibrationBanner(data);
        renderPhase4TestsGrid();
        renderPhase4EmbeddingsGrid();

        if (!data.activa) {
          clearInterval(state.calPollTimer);
          state.calPollTimer = null;
          if (allBtn) allBtn.disabled = false;
          if (embBtn) embBtn.disabled = false;
          await Promise.all([loadCatalog(), loadBook(false), refreshStatus()]);
          const res = data.resumen || {};
          if ((res.errores || 0) > 0) {
            showToast(
              `Tests terminados: ${res.completados || 0} OK, ${res.errores} con error (revisa el aviso).`,
              "info"
            );
          } else {
            showToast("Tests de precisión completados", "ok");
          }
        }
      } catch (_) {}
    };

    tick();
    state.calPollTimer = setInterval(tick, 1200);
  }

  function classifyGenerativeSpeed(tokS) {
    const v = Number(tokS);
    if (!Number.isFinite(v) || v <= 0) return null;
    if (v < 2) {
      return {
        label: "Muy lento",
        desc: "Experiencia de espera excesiva. Solo recomendable para tareas puntuales o procesos desatendidos.",
        cls: "speed-tier-very-slow",
      };
    }
    if (v < 5) {
      return {
        label: "Lento",
        desc: "Utilizable, pero la conversación puede resultar pesada.",
        cls: "speed-tier-slow",
      };
    }
    if (v < 10) {
      return {
        label: "Aceptable",
        desc: "Mínimo razonable para un usuario paciente. Adecuado para tareas no interactivas.",
        cls: "speed-tier-acceptable",
      };
    }
    if (v < 20) {
      return {
        label: "Bueno",
        desc: "Experiencia conversacional razonablemente fluida.",
        cls: "speed-tier-good",
      };
    }
    if (v < 40) {
      return {
        label: "Muy bueno",
        desc: "Conversación cómoda, programación y uso frecuente.",
        cls: "speed-tier-very-good",
      };
    }
    if (v < 60) {
      return {
        label: "Excelente",
        desc: "Respuesta rápida y experiencia muy fluida.",
        cls: "speed-tier-excellent",
      };
    }
    return {
      label: "Sobresaliente",
      desc: "Generación muy rápida; especialmente interesante para agentes y tareas iterativas.",
      cls: "speed-tier-outstanding",
    };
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
    syncRightActivityState();
  }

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

  function openModelDetailInspector(modelId) {
    const m = (state.models || []).find((x) => x.id === modelId);
    const box = $("right-model-detail");
    if (!m || !box) return;

    state.selectedDetailModelId = m.id;
    document.querySelectorAll(".phase4-card[data-model-detail]").forEach((el) => {
      el.classList.toggle("phase4-card-selected", el.getAttribute("data-model-detail") === m.id);
    });

    const af = m.afinamiento || {};
    const desg = af.precision_desglose || {};
    const cam = m.cam_ficha || null;
    const scoreGen = af.score_general != null ? Number(af.score_general) : null;
    const prec = af.precision_pct != null ? Number(af.precision_pct) : null;
    const tokS = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
    const segPct = cam?.seguridad_fiabilidad?.seguridad_score_pct != null
      ? Number(cam.seguridad_fiabilidad.seguridad_score_pct)
      : null;

    const scoreTier = classifyScoreGeneral(scoreGen);
    const precTier = classifyPrecisionPct(prec);
    const speedTier = tokS != null ? classifyGenerativeSpeed(tokS) : null;
    const secTier = classifySecurityPct(segPct);
    const ttftTier = classifyTtftMs(ttftMs);

    const isEmbedding = m.categoria === "embedding" || desg.tipo === "embedding";
    let _mkWinBadge = () => "";
    let veredicto = isEmbedding
      ? "Ejecuta «Auto (2 en 1)» para obtener el barrido hardware óptimo y todas las métricas reales de recuperación RAG."
      : "Ejecuta «Auto (4 en 1)» para obtener todas las métricas reales de calidad, velocidad, CAM y 16 Especialidades.";
    if (isEmbedding) {
      if (desg.tipo === "embedding" && scoreGen != null) {
        if (scoreGen >= 80) {
          veredicto = "★ Motor RAG sobresaliente: excelente equilibrio entre precisión semántica (Top-1/Recall@3), código AST y velocidad de indexación.";
        } else if (scoreGen >= 60) {
          veredicto = "✓ Motor RAG sólido: válido para búsquedas en documentos y código. Compara su Idioma y Código AST frente al ganador.";
        } else {
          veredicto = "⚠ Rendimiento RAG moderado/bajo en las pruebas. Úsalo solo si priorizas mínimo consumo de RAM/disco.";
        }
      }
    } else if (scoreGen != null && tokS != null) {
      if (scoreGen < 50 && tokS >= 30) {
        veredicto = "⚡ Muy rápido pero con capacidad limitada: ideal para micro-tareas, clasificación o borradores rápidos; evita usarlo para código complejo o decisiones críticas.";
      } else if (scoreGen >= 75 && tokS >= 10) {
        veredicto = "★ Muy equilibrado: combina buena fiabilidad y escritura fluida. Recomendable para chat diario, documentos y programación.";
      } else if (scoreGen >= 65 && tokS < 10) {
        veredicto = "🧠 Alta calidad pero lento al escribir: úsalo cuando priorices respuestas precisas sobre la inmediatez.";
      } else if (scoreGen >= 55) {
        veredicto = "✓ Apto para uso general moderado. Revisa las barras de Código AST, JSON y Seguridad antes de asignarle tareas críticas.";
      } else {
        veredicto = "⚠ Rendimiento global bajo en pruebas. Recomendable solo para pruebas o tareas muy sencillas.";
      }
    }

    const items = [];
    const _mkTierCls = (val, type) => classifyMetric5Tier(val, type)?.cls || "";
    const _mkTierLbl = (val, type) => {
      const t = classifyMetric5Tier(val, type);
      return t ? `Valoración ${t.label}: ${t.explain}` : "";
    };

    if (isEmbedding) {
      const embsDisk = (state.models || []).filter((x) => x.en_disco && x.categoria === "embedding");
      const embWinners = computeMetricWinners(embsDisk, {
        score: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.score_general : null),
        top1: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.top1_pct : null),
        idioma: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.idioma_pct : null),
        codigo: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.codigo_pct : null),
        emb_s: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.emb_por_s : null),
      });
      const _mkEmbWinBadge = (key, val) => {
        const w = getMetricWinnerState(embWinners, key, val);
        if (!w.isWinner) return "";
        return w.isTie
          ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
          : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
      };
      const hasEmb = desg.tipo === "embedding";
      const embS = hasEmb && desg.emb_por_s ? Number(desg.emb_por_s) : null;
      items.push({
        title: "Score General RAG",
        val: hasEmb && scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--",
        cls: _mkTierCls(hasEmb ? scoreGen : null, "pct"),
        badge: (scoreTier && hasEmb ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + _mkEmbWinBadge("score", hasEmb ? scoreGen : null),
        explain: `${_mkTierLbl(hasEmb ? scoreGen : null, "pct")} Nota global del motor de embeddings combinando precisión de recuperación (Top-1, Recall@3, MRR), calidad semántica y velocidad.`.trim(),
      });
      items.push({
        title: "Recuperación Exacta (Top-1 / Recall@3 / MRR)",
        val: hasEmb && desg.top1_pct != null ? `${desg.top1_pct}% / ${desg.recall3_pct ?? "--"}% / ${desg.mrr_pct ?? "--"}%` : "--",
        cls: _mkTierCls(hasEmb ? desg.top1_pct : null, "pct"),
        badge: _mkEmbWinBadge("top1", hasEmb ? desg.top1_pct : null),
        explain: `${_mkTierLbl(hasEmb ? desg.top1_pct : null, "pct")} Top-1 mide si el primer fragmento recuperado es el correcto; Recall@3 si aparece entre los 3 primeros; MRR la posición media del acierto.`.trim(),
      });
      items.push({
        title: "Especialidad: Idioma y Código AST",
        val: hasEmb ? `Idioma ${desg.idioma_pct ?? "--"}% · Código ${desg.codigo_pct ?? "--"}%` : "--",
        cls: _mkTierCls(hasEmb ? desg.idioma_pct : null, "pct"),
        badge: _mkEmbWinBadge("idioma", hasEmb ? desg.idioma_pct : null) + _mkEmbWinBadge("codigo", hasEmb ? desg.codigo_pct : null),
        explain: "Indica el rendimiento específico recuperando documentos en tu idioma frente a fragmentos de código fuente y símbolos AST.",
      });
      items.push({
        title: "Velocidad de Indexación y Latencia",
        val: embS != null ? `${embS.toFixed(1)} frag/s${desg.dimensiones ? ` (${desg.dimensiones}d)` : ""}` : "Sin medir",
        cls: _mkTierCls(embS, "emb_s"),
        badge: _mkEmbWinBadge("emb_s", embS),
        explain: `${_mkTierLbl(embS, "emb_s")} Fragmentos indexados por segundo al añadir carpetas o documentos.${desg.latencia_p95_ms ? ` Latencia P95: ${desg.latencia_p95_ms} ms.` : ""}`.trim(),
      });
      if (hasEmb && desg.ndcg5_pct != null) {
        items.push({
          title: "Calidad Avanzada (nDCG@5 / Recall@5 / Robustez)",
          val: `${desg.ndcg5_pct}% / ${desg.recall5_pct ?? "--"}% / ${desg.robustez_pct ?? "--"}%`,
          cls: _mkTierCls(desg.ndcg5_pct, "pct"),
          badge: "",
          explain: "nDCG@5 evalúa el orden de relevancia en los 5 primeros resultados; Robustez mide estabilidad ante consultas ambiguas o con ruido.",
        });
      }
    } else {
      const localesGen = (state.models || []).filter((x) => x.en_disco && x.categoria !== "embedding");
      const genWinners = computeMetricWinners(localesGen, {
        score: (x) => x.afinamiento?.score_general,
        prec: (x) => x.afinamiento?.precision_pct,
        tok_s: (x) => (x.afinamiento?.tok_s_medido && Number(x.afinamiento.tok_s_medido) > 0 ? Number(x.afinamiento.tok_s_medido) : null),
        seg: (x) => x.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct,
      });

      _mkWinBadge = (key, val) => {
        const w = getMetricWinnerState(genWinners, key, val);
        if (!w.isWinner) return "";
        return w.isTie
          ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
          : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
      };

      items.push({
        title: "Score General (Nota Global)",
        val: scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--",
        cls: _mkTierCls(scoreGen, "pct"),
        badge: (scoreTier ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + _mkWinBadge("score", scoreGen),
        explain: `${_mkTierLbl(scoreGen, "pct")} Qué es: media ponderada de calidad de respuestas, precisión técnica, eficiencia y rendimiento. Cómo afecta: es el indicador principal para elegir modelo; un modelo muy rápido con Score bajo cometerá más errores.`.trim(),
      });
      items.push({
        title: "Precisión y Desglose Técnico",
        val: prec != null ? `${prec.toFixed(1)}%` : "--",
        cls: _mkTierCls(prec, "pct"),
        badge: (precTier ? `<span class="param-chip ${precTier.cls}">${esc(precTier.label)}</span>` : "") + _mkWinBadge("prec", prec),
        explain: `${_mkTierLbl(prec, "pct")} Desglose: JSON (${desg.json_pct ?? "--"}%), Código AST (${desg.codigo_pct ?? desg.clinico_pct ?? "--"}%), Fidelidad a datos (${desg.factual_pct ?? "--"}%), Instrucciones (${desg.instrucciones_pct ?? "--"}%) y Herramientas (${desg.herramientas_pct ?? "--"}%). Si Código o Tools es bajo (p. ej. 0%), no lo elijas para programar ni para agentes.`.trim(),
      });
      items.push({
        title: "Velocidad Generativa (t/s)",
        val: tokS != null ? `${tokS.toFixed(1)} tok/s (~${(tokS * 0.75).toFixed(1)} pal/s)` : "Sin medir",
        cls: _mkTierCls(tokS, "tok_s"),
        badge: (speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : "") + _mkWinBadge("tok_s", tokS),
        explain: `${_mkTierLbl(tokS, "tok_s")} ${speedTier ? speedTier.desc : ""} Marca la comodidad de lectura, pero nunca debe sustituir al Score General.`.trim(),
      });
      items.push({
        title: "TTFT P95 (Espera inicial)",
        val: ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s (${ttftMs} ms)` : "--",
        cls: ttftMs != null ? (ttftMs <= 1500 ? "metric-tier-very-good" : ttftMs <= 3000 ? "metric-tier-good" : ttftMs <= 5000 ? "metric-tier-acceptable" : ttftMs <= 8000 ? "metric-tier-bad" : "metric-tier-unacceptable") : "",
        badge: ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}</span>` : "",
        explain: "Qué es: tiempo desde que envías tu mensaje hasta que aparece la primera palabra. Cómo afecta: si supera 4-5s notarás una pausa inicial al enviar contexto o documentos largos.",
      });
    }
    const cfgGanadora = {
      hardware: m.afinamiento
        ? {
            n_gpu_layers: af.n_gpu_layers,
            ctx_size: af.ctx_size,
            kv_cache_tipo: af.kv_cache_tipo,
            batch_size: af.batch_size,
            ubatch_size: af.ubatch_size,
            flash_attn: af.flash_attn,
            threads: af.threads,
            tok_s_medido: af.tok_s_medido,
          }
        : null,
      cam: cam
        ? {
            punto_dulce: cam.limites_detectados?.punto_dulce,
            mejor_sampling: cam.mejor_sampling,
            prompt_precision: cam.perfiles_descubiertos?.precision?.prompt_nombre,
            estrategia_ganadora: cam.estrategias_razonamiento?.estrategia_ganadora,
          }
        : null,
    };
    const winnerConfigHtml = renderWinnerConfigSummaryHtml(cfgGanadora);

    let tempCategoriesHtml = "";
    if (cam && cam.perfiles_descubiertos) {
      const perf = cam.perfiles_descubiertos || {};
      const lim = cam.limites_detectados || {};
      const curva = Array.isArray(cam.curva_temperatura) ? cam.curva_temperatura : [];
      const catRows = CAM_CATEGORIAS_USO.map((cat) => {
        const p = perf[cat.key];
        if (!p) return "";
        const tVal = p.temperature != null ? Number(p.temperature).toFixed(2) : "--";
        const paraQue = p.para_que || cat.para_que;
        const promptTxt = p.prompt_nombre ? `Prompt: ${p.prompt_nombre}` : "";
        const sampTxt = p.sampling ? `Sampling: ${p.sampling}` : "";
        const metaTxt = [promptTxt, sampTxt].filter(Boolean).join(" · ");
        return `
          <div class="temp-cat-row">
            <div class="temp-cat-row-head">
              <strong>${esc(p.nombre || cat.nombre)}</strong>
              <span class="badge badge-indigo">T = ${esc(tVal)}</span>
            </div>
            <div class="muted-text">${esc(paraQue)}</div>
            ${metaTxt ? `<div class="muted-text" style="font-size:10.5px;">${esc(metaTxt)}</div>` : ""}
          </div>
        `;
      })
        .filter(Boolean)
        .join("");

      const curvaHtml = curva.length
        ? `<details class="tuning-extra-details" style="margin-top:6px;">
             <summary>Curva de temperaturas analizadas (${curva.length} puntos)</summary>
             <div class="hist-run-events" style="margin-top:4px;">
               ${curva
                 .map(
                   (pt) =>
                     `<div>T=${Number(pt.temperature).toFixed(1)} → Precisión ${Number(pt.precision_pct ?? 0).toFixed(0)}% · Creat. útil ${Number(pt.creatividad_util_pct ?? 0).toFixed(0)}% · Coherencia ${Number(pt.coherencia_pct ?? 0).toFixed(0)}%</div>`
                 )
                 .join("")}
             </div>
           </details>`
        : "";

      tempCategoriesHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Mejores Temperaturas por Categoría de Uso</strong>
            <span><span class="badge badge-cyan">Punto dulce T=${lim.punto_dulce ?? "--"}</span></span>
          </div>
          <div class="model-detail-explain">
            Se analizan todas las temperaturas (${curva.length ? `${curva.length} puntos` : "escala completa"}) y se asigna la óptima según para qué uses el modelo.
            ${lim.limite_fiabilidad != null ? ` Fiabilidad &lt;70% desde T=${lim.limite_fiabilidad}.` : ""}
            ${lim.limite_coherencia != null ? ` Coherencia &lt;60% desde T=${lim.limite_coherencia}.` : ""}
          </div>
          <div class="temp-cat-list">${catRows}</div>
          ${curvaHtml}
        </div>
      `;
    }

    const histModelHtml = renderCalibrationHistoryHtml(m.afinamiento_historial || [], false);

    items.push({
      title: "Configuración Hardware (ngl · ctx · KV · batch)",
      val: `ngl=${af.n_gpu_layers ?? "--"} · ctx=${af.ctx_size ?? "--"} · KV=${esc(af.kv_cache_tipo || "--")}`,
      badge: "",
      explain: `Qué es: ngl son capas en GPU (0 = solo CPU), ctx la memoria máxima de conversación, KV el formato de caché, batch=${af.batch_size ?? "--"}${af.ubatch_size ? `, ubatch=${af.ubatch_size}` : ""}${af.flash_attn != null ? `, FlashAttention=${af.flash_attn ? "ON" : "OFF"}` : ""}${af.threads ? `, threads=${af.threads}` : ""}.`,
    });
    if (cam) {
      items.push({
        title: "Calibración CAM, Razonamiento y Seguridad",
        val: `Hold-out: ${cam.validacion_holdout?.holdout_score_pct ?? "--"}% · Contexto: ${cam.contexto_memoria?.contexto_score_pct ?? "--"}% · Seg.: ${segPct ?? "--"}%`,
        cls: _mkTierCls(segPct, "pct"),
        badge: (secTier ? `<span class="param-chip ${secTier.cls}">${esc(secTier.label)}</span>` : "") + _mkWinBadge("seg", segPct),
        explain: `${_mkTierLbl(segPct, "pct")} Sampling ganador: ${cam.mejor_sampling?.nombre || "--"} (top_p=${cam.mejor_sampling?.top_p ?? "--"}, min_p=${cam.mejor_sampling?.min_p ?? "--"}, repeat_penalty=${cam.mejor_sampling?.repeat_penalty ?? "--"}). Estrategia de razonamiento ganadora: ${cam.estrategias_razonamiento?.estrategia_ganadora || "--"}.`.trim(),
      });
    }

    const pil = m.pilares_globales || {};
    let pilaresHtml = "";
    let rolesGuideHtml = "";
    let descartePanelHtml = "";

    if (!isEmbedding) {
      const espSc = m.especialidades_resumen?.especialidades_scores || {};
      const _avgDisp = (arr) => {
        const ns = arr.filter((v) => v != null && Number.isFinite(Number(v))).map(Number);
        return ns.length ? Math.round((ns.reduce((a, b) => a + b, 0) / ns.length) * 10) / 10 : null;
      };
      const _tierRol = (sc) => {
        if (sc == null) return { txt: "Sin datos", cls: "badge-muted" };
        if (sc >= 85) return { txt: "Excelente", cls: "badge-emerald" };
        if (sc >= 70) return { txt: "Adecuado", cls: "badge-indigo" };
        if (sc >= 50) return { txt: "Limitado", cls: "badge-amber" };
        return { txt: "No recomendado", cls: "badge-muted" };
      };
      const _calcRoles = (mod) => {
        const d = mod.afinamiento?.precision_desglose || {};
        const es = mod.especialidades_resumen?.especialidades_scores || {};
        const ts = Number(mod.afinamiento?.tok_s_medido || 0);
        const viab = mod.pilares_globales?.viabilidad_operativa ?? (ts > 0 ? Math.min(100, (ts / (ts + 15)) * 100) : null);
        return [
          {
            id: "programacion",
            nombre: "Programación",
            metricas: "Código AST · Parches · Tools · Obediencia",
            score: _avgDisp([d.codigo_pct, es.codigo_parches, es.tool_calling_json, es.obediencia_prompt]),
          },
          {
            id: "analisis",
            nombre: "Análisis y Contexto",
            metricas: "Contexto · Orquestador · Fidelidad · Prudencia",
            score: _avgDisp([es.mucho_contexto, es.orquestador, d.factual_pct, es.abstencion_incertidumbre]),
          },
          {
            id: "critico",
            nombre: "Pensamiento Crítico / Validador",
            metricas: "Validador · Revisor · Prudencia · Obediencia",
            score: _avgDisp([es.validador_decisiones, es.seguridad_revisor, es.abstencion_incertidumbre, es.obediencia_prompt]),
          },
          {
            id: "resumenes",
            nombre: "Resúmenes y Biblioteca RAG",
            metricas: "Resúmenes · Citas · Fidelidad · Internet",
            score: _avgDisp([es.resumenes, es.rag_citas, d.factual_pct, es.internet]),
          },
          {
            id: "rapido",
            nombre: "Triage / Micro-tareas rápidas",
            metricas: "Triage · JSON · Extracción · Viabilidad",
            score: _avgDisp([es.rapido_triage, d.json_pct, es.extraccion_estructurada, viab]),
          },
        ];
      };

      const pFiab = pil.fiabilidad_obediencia;
      const pEstr = pil.estructura_decision;
      const pViab = pil.viabilidad_operativa;
      if (pFiab != null || pEstr != null || pViab != null) {
        pilaresHtml = `
          <div class="model-detail-item">
            <div class="model-detail-item-head">
              <strong>3 Pilares Globales (Score General)</strong>
              <span class="badge badge-indigo">${pil.score_3pilares != null ? `${Number(pil.score_3pilares).toFixed(1)}/100` : "--"}</span>
            </div>
            <div class="model-detail-explain">
              <strong>Fiabilidad y obediencia:</strong> ${pFiab != null ? `${pFiab}%` : "--"} (no inventa, cita, obedece y se abstiene) ·
              <strong>Estructura y decisión:</strong> ${pEstr != null ? `${pEstr}%` : "--"} (JSON, orquestación, validación y tools) ·
              <strong>Viabilidad operativa:</strong> ${pViab != null ? `${pViab}%` : "--"} (velocidad y espera real).
            </div>
          </div>`;
      }

      const misRoles = _calcRoles(m);
      const fuertes = misRoles.filter((r) => r.score != null && r.score >= 80).map((r) => r.nombre);
      const debiles = misRoles.filter((r) => r.score != null && r.score < 60).map((r) => r.nombre);
      rolesGuideHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Guía de Roles (¿Para qué usar este modelo?)</strong>
          </div>
          <div class="model-detail-explain" style="margin-bottom:6px;">
            ${fuertes.length ? `<strong>Destaca en:</strong> ${esc(fuertes.join(", "))}. ` : ""}
            ${debiles.length ? `<strong>Flojea en:</strong> ${esc(debiles.join(", "))}.` : (!fuertes.length ? "Evalúa las 16 Especialidades para obtener el diagnóstico por rol." : "")}
          </div>
          ${misRoles
            .map((r) => {
              const t = _tierRol(r.score);
              return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;">
                <div><strong>${esc(r.nombre)}</strong><div class="muted-text" style="font-size:10.5px;">${esc(r.metricas)}</div></div>
                <span class="badge ${t.cls}">${r.score != null ? `${r.score}% · ` : ""}${esc(t.txt)}</span>
              </div>`;
            })
            .join("")}
        </div>`;

      const otros = (state.models || []).filter((x) => x.en_disco && x.categoria !== "embedding" && x.id !== m.id && x.afinamiento);
      const superadoEn = [];
      let dominadoPor = null;
      for (const r of misRoles) {
        if (r.score == null) continue;
        let mejor = null;
        for (const o of otros) {
          const ro = _calcRoles(o).find((z) => z.id === r.id);
          if (ro && ro.score != null && ro.score > r.score + 0.5) {
            if (!mejor || ro.score > mejor.score) mejor = { id: o.id, score: ro.score };
          }
        }
        if (mejor) superadoEn.push(`${r.nombre} (${mejor.id}: ${mejor.score}% vs ${r.score}%)`);
      }
      if (pil.score_3pilares != null) {
        for (const o of otros) {
          const sp = o.pilares_globales?.score_3pilares;
          if (sp != null && sp > pil.score_3pilares + 3) {
            if (!dominadoPor || sp > dominadoPor.score) dominadoPor = { id: o.id, score: sp };
          }
        }
      }
      const motivoSugerido = superadoEn.length
        ? `Superado en ${superadoEn.length} rol(es)${dominadoPor ? ` y en Score 3 Pilares por ${dominadoPor.id} (${dominadoPor.score})` : ""}.`
        : "Descartado manualmente desde la guía de modelo.";
      descartePanelHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Comparativa y Descarte</strong>
            <span class="badge ${dominadoPor && superadoEn.length >= 4 ? "badge-amber" : "badge-muted"}">${dominadoPor && superadoEn.length >= 4 ? "Candidato a descarte" : "Conservar / Revisar"}</span>
          </div>
          <div class="model-detail-explain" style="margin-bottom:6px;">
            ${superadoEn.length ? `<strong>Superado en:</strong><br/>${superadoEn.map((s) => `• ${esc(s)}`).join("<br/>")}` : "Ningún otro modelo en disco lo supera claramente en los roles medidos."}
          </div>
          ${m.en_disco ? `<button id="btn-discard-model-from-detail" class="btn btn-outline btn-xs" type="button" style="color:var(--accent-rose);border-color:var(--accent-rose);" data-model="${esc(m.id)}" data-motivo="${esc(motivoSugerido)}">Descartar y archivar modelo</button>` : ""}
        </div>`;
    }

    box.innerHTML = `
      <div class="model-detail-head">
        <div>
          <strong>${esc(m.id)}</strong>
          <div class="muted-text">${Number(m.tamano_gb).toFixed(2)} GB · ${esc(m.categoria || "general")} · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
        </div>
        <button id="btn-close-model-detail" class="btn btn-ghost btn-xs" type="button" title="Cerrar detalle">&times;</button>
      </div>
      <div class="model-detail-verdict">${esc(veredicto)}</div>
      ${pilaresHtml}
      ${rolesGuideHtml}
      ${descartePanelHtml}
      ${winnerConfigHtml}
      ${tempCategoriesHtml}
      ${items
        .map(
          (it) => `
          <div class="model-detail-item ${esc(it.cls || "")}">
            <div class="model-detail-item-head">
              <strong>${esc(it.title)}</strong>
              <span>${it.badge} <strong>${esc(it.val)}</strong></span>
            </div>
            <div class="model-detail-explain">${esc(it.explain)}</div>
          </div>`
        )
        .join("")}
      ${m.categoria !== "embedding" ? `<div id="model-detail-specialties" class="model-detail-item"><div class="model-detail-item-head"><strong>16 Especialidades (Radar SQLite)</strong><span class="muted-text">${m.especialidades_resumen ? `${Number(m.especialidades_resumen.score_global).toFixed(1)}% (${m.especialidades_resumen.especialidades_evaluadas}/16)` : "Sin evaluar"}</span></div><div class="model-detail-explain" id="model-detail-specialties-body">${m.especialidades_resumen ? "Cargando desglose de las 16 especialidades..." : "Pulsa «16 Especialidades» en la tarjeta para evaluar este modelo."}</div></div>` : ""}
      ${histModelHtml}
      ${renderTuningExtraGuideHtml()}
    `;
    box.classList.remove("hidden");
    $("btn-close-model-detail")?.addEventListener("click", closeModelDetailInspector);
    $("btn-discard-model-from-detail")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const mid = btn.getAttribute("data-model");
      const mot = btn.getAttribute("data-motivo") || "Descartado desde guía de modelo";
      if (!mid) return;
      btn.disabled = true;
      try {
        await api("/api/models/archive", {
          method: "POST",
          body: JSON.stringify({ modelo_id: mid, motivo: mot }),
        });
        showToast(`Modelo '${mid}' descartado y archivado.`, "ok");
        closeModelDetailInspector();
        await Promise.all([loadCatalog(), refreshStatus()]);
      } catch (err) {
        showToast(err.message || "No se pudo descartar el modelo", "err");
        btn.disabled = false;
      }
    });
    if (m.categoria !== "embedding") {
      api(`/api/metrics/specialties/profile?modelo_id=${encodeURIComponent(m.id)}`)
        .then((perfil) => {
          const cont = $("model-detail-specialties-body");
          if (!cont || state.selectedDetailModelId !== m.id) return;
          const radar = perfil?.radar || {};
          const entradas = Object.values(radar);
          if (!entradas.length) {
            cont.textContent = "Aún no hay resultados guardados para este modelo. Pulsa «16 Especialidades» para evaluarlo.";
            return;
          }
          const filas = entradas
            .sort((a, b) => Number(b.score || 0) - Number(a.score || 0))
            .map(
              (r) => `<div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;">
                <span><strong>${esc(r.especialidad)}</strong> <span class="muted-text">(${esc(r.bloque)})</span></span>
                <span><strong>${Number(r.score).toFixed(0)}%</strong> · fiab ${Number(r.fiabilidad).toFixed(0)}% · ${Number(r.latencia_s).toFixed(2)}s</span>
              </div>`
            )
            .join("");
          cont.innerHTML = `<div style="margin-bottom:4px;"><strong>Global: ${Number(perfil.score_global || 0).toFixed(1)}%</strong> (${perfil.especialidades_evaluadas}/${perfil.especialidades_totales})</div>${filas}`;
        })
        .catch(() => {});
    }
    setRightActivityVisible(true, true);
    syncRightActivityState();
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderPhase4TestsGrid() {
    const grid = $("phase4-models-grid");
    if (!grid) return;
    const locales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding");
    if (!locales.length) {
      grid.innerHTML = `<div class="card analytics-card"><p class="muted-text">No hay modelos generativos en disco. Vuelve a la Fase 1 para descargar uno.</p></div>`;
      return;
    }

    const ESP_TILES = [
      ["internet", "Internet"],
      ["mucho_contexto", "Contexto"],
      ["rag_citas", "Citas"],
      ["resumenes", "Resúmenes"],
      ["codigo_parches", "Parches"],
      ["seguridad_revisor", "Revisor"],
      ["extraccion_estructurada", "Extracción"],
      ["memoria_multiturno", "Memoria"],
      ["rapido_triage", "Triage"],
      ["abstencion_incertidumbre", "Prudencia"],
      ["obediencia_prompt", "Obediencia"],
      ["orquestador", "Orquestador"],
      ["validador_decisiones", "Validador"],
      ["tool_calling_json", "Tools"],
      ["multilingue", "Multilingüe"],
      ["redaccion_tecnica", "Redacción"],
    ];

    const winnerSelectors = {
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
      winnerSelectors[`esp_${espId}`] = (x) => x.especialidades_resumen?.especialidades_scores?.[espId];
    }
    const genWinners = computeMetricWinners(locales, winnerSelectors);

    grid.innerHTML = locales
      .map((m) => {
        try {
        const af = m.afinamiento || {};
        const job = state.calibrationJobs[m.id];
        const testing = job && job.estado === "probando";
        const queued = job && job.estado === "en_cola";
        const errMsg = job && job.estado === "error" ? job.error : null;
        const prec = af.precision_pct;
        const scoreGen = af.score_general;
        const desg = af.precision_desglose || {};
        const hasLlama = Boolean(af.tok_s_medido && Number(af.tok_s_medido) > 0);
        const hasTests = prec != null;
        const hasCam = Boolean(m.cam_ficha);
        const allThreeDone = hasLlama && hasTests && hasCam;
        const nothingDone = !hasLlama && !hasTests && !hasCam;
        const cardStatusCls = allThreeDone
          ? "phase4-card-complete"
          : nothingDone
            ? "phase4-card-untouched"
            : "";
        const speedTier = hasLlama ? classifyGenerativeSpeed(af.tok_s_medido) : null;
        const scoreTier = classifyScoreGeneral(scoreGen);
        const precTier = classifyPrecisionPct(prec);
        const segPct = m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct;
        const secTier = classifySecurityPct(segPct);
        const ttftTier = classifyTtftMs(desg.ttft_p95_ms);
        const selectedCls = state.selectedDetailModelId === m.id ? "phase4-card-selected" : "";

        const heroScoreHtml = scoreGen != null && scoreTier
          ? `<div class="phase4-hero-score">
               <div class="phase4-hero-score-top">
                 <span class="phase4-hero-score-val">Score: ${Number(scoreGen).toFixed(1)}/100</span>
                 <span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>
               </div>
               <div class="phase4-score-track"><div class="phase4-score-fill" style="width:${Math.min(100, Math.max(3, Number(scoreGen)))}%;background:${scoreTier.color};"></div></div>
             </div>`
          : `<div class="phase4-hero-score"><div class="phase4-hero-score-top"><span class="muted-text">Score General: --/100</span><span class="badge badge-muted">Sin evaluar</span></div></div>`;

        const ttftMsVal = desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
        const ttftFmt = ttftMsVal != null
          ? (ttftMsVal >= 1000 ? `${(ttftMsVal / 1000).toFixed(1)} s` : `${Math.round(ttftMsVal)} ms`)
          : "";
        const tokSVal = hasLlama ? Number(af.tok_s_medido) : null;
        const velMediaPillTxt = tokSVal != null ? `Vel. Media ${tokSVal.toFixed(1)} tok/s` : "";
        const speedChipCls = speedTier ? speedTier.cls : "badge-muted";
        const paramPillsHtml = (secTier || ttftTier || tokSVal != null)
          ? `<div class="phase4-param-pills">
               ${secTier ? `<span class="param-chip ${secTier.cls}">Seguridad ${Number(segPct).toFixed(0)}%</span>` : ""}
               ${ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}${ttftFmt ? ` (${ttftFmt})` : ""}</span>` : ""}
               ${tokSVal != null ? `<span class="param-chip ${speedChipCls}">${esc(velMediaPillTxt)}</span>` : ""}
             </div>`
          : "";

        const precBadge = testing
          ? `<span class="badge badge-indigo">Probando ${job.paso}/${job.total_pasos}</span>`
          : queued
            ? `<span class="badge badge-cyan">En cola</span>`
            : errMsg
              ? `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>`
              : prec == null
                ? `<span class="badge badge-muted">Sin tests</span>`
                : "";
        const liveProgress = testing
          ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(8, job.pct || 0))}%"></div></div>
             <div class="muted-text">${esc(job.paso_texto || "Ejecutando tests...")}</div>`
          : errMsg
            ? `<div class="muted-text" style="color:#fda4af;">${esc(errMsg)}</div>`
            : "";
        const isClinico = m.categoria === "clinico" || (desg.clinico_pct != null && desg.codigo_pct == null);
        const codeLabel = isClinico ? "Razonamiento clínico" : "Código AST";
        const codeVal = isClinico ? desg.clinico_pct : desg.codigo_pct;

        const evalSummaryTxt = buildEvalSummaryText([
          { label: "Formato JSON", val: desg.json_pct, tier: classifyMetric5Tier(desg.json_pct, "pct"), win: getMetricWinnerState(genWinners, "json", desg.json_pct) },
          { label: codeLabel, val: codeVal, tier: classifyMetric5Tier(codeVal, "pct"), win: getMetricWinnerState(genWinners, "code", codeVal) },
          { label: "Fidelidad datos", val: desg.factual_pct, tier: classifyMetric5Tier(desg.factual_pct, "pct"), win: getMetricWinnerState(genWinners, "factual", desg.factual_pct) },
          { label: "Score General", val: scoreGen, tier: classifyMetric5Tier(scoreGen, "pct"), win: getMetricWinnerState(genWinners, "score", scoreGen) },
          { label: "Velocidad", val: tokSVal, tier: classifyMetric5Tier(tokSVal, "tok_s"), win: getMetricWinnerState(genWinners, "tok_s", tokSVal) },
        ]);

        const espRes = m.especialidades_resumen;
        const espScore = espRes && espRes.score_global != null ? Number(espRes.score_global) : null;
        const espScores = espRes?.especialidades_scores || {};
        const espTokS = espRes?.especialidades_tok_s || {};
        const espTemps = espRes?.especialidades_temps || {};
        const espTilesHtml = ESP_TILES.map(([espId, espLabel]) => {
          const val = espScores[espId] != null ? Number(espScores[espId]) : null;
          const tps = espTokS[espId] != null ? Number(espTokS[espId]) : null;
          const temp = espTemps[espId] != null ? Number(espTemps[espId]) : null;
          const partes = [];
          if (val != null) partes.push(`${Math.round(val)}%`);
          if (tps != null) partes.push(`${tps.toFixed(1)} t/s`);
          if (temp != null) partes.push(`T=${temp.toFixed(1)}`);
          return renderMetricTileHtml(espLabel, val, partes.length ? partes.join(" · ") : "--", "pct", genWinners, `esp_${espId}`);
        }).join("");
        const porCat = desg.por_categoria || {};
        const camPerf = m.cam_ficha?.perfiles_descubiertos || {};
        const _fmtCatVal = (val, catKey, dec = 1) => {
          if (val == null) return "--";
          const st = porCat[catKey];
          const partes = [`${dec === 0 ? Math.round(Number(val)) : Number(val).toFixed(dec)}%`];
          if (st?.tok_s_p50 != null) partes.push(`${Number(st.tok_s_p50).toFixed(1)} t/s`);
          const camKey = catKey === "codigo" ? "codigo_refactor" : "precision";
          const tVal = camPerf[camKey]?.temperature;
          if (tVal != null) partes.push(`T=${Number(tVal).toFixed(1)}`);
          return partes.join(" · ");
        };
        return `
          <div class="card phase4-card ${cardStatusCls} ${selectedCls}" data-model-detail="${esc(m.id)}">
            <div class="row-between" style="align-items:flex-start;">
              <div>
                <strong style="font-size:14.5px;">${esc(m.id)}</strong>
                <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(1)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
              </div>
              ${precBadge}
            </div>
            ${heroScoreHtml}
            ${paramPillsHtml}
            ${liveProgress}
            <div class="phase4-scores">
              ${renderMetricTileHtml("Precisión", prec, prec != null ? `${Number(prec).toFixed(1)}%` : "--", "pct", genWinners, "prec")}
              ${renderMetricTileHtml("Formato JSON", desg.json_pct, _fmtCatVal(desg.json_pct, "json", 0), "pct", genWinners, "json")}
              ${renderMetricTileHtml(codeLabel, codeVal, _fmtCatVal(codeVal, isClinico ? "clinico" : "codigo", 1), "pct", genWinners, "code")}
              ${renderMetricTileHtml("Fidelidad", desg.factual_pct, _fmtCatVal(desg.factual_pct, "factual", 0), "pct", genWinners, "factual")}
            </div>
            <div class="phase4-scores" style="margin-top:4px;">
              ${espTilesHtml}
            </div>
            <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:6px;">
              <button type="button" class="btn btn-primary btn-sm btn-phase4-auto" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Precisión -> 3) Calibrar CAM -> 4) 16 Especialidades">
                ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (4 en 1)"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
                ${prec != null ? "Repetir Tests" : "Tests Precisión"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-cam" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Calibración Adaptativa CAM: descubre temperatura, sampling, prompt P0-P4, límites y perfiles">
                Calibrar CAM
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-specialties" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Evalúa las 16 especialidades (orquestador, validador, obediencia AGENTS.md, RAG, internet, mucho contexto, resúmenes, triage rápido...) y guarda todo en SQLite">
                ${espRes ? "Repetir 16 Esp." : "16 Especialidades"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
                Barrido llama.cpp
              </button>
            </div>
            <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-open-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
          </div>
        `;
        } catch (errCard) {
          console.error("Error renderizando tarjeta de modelo:", m?.id, errCard);
          return `<div class="card phase4-card"><strong>${esc(m?.id || "modelo")}</strong><div class="muted-text" style="color:var(--accent-rose);">Error visual aislado: ${esc(errCard?.message || errCard)}</div></div>`;
        }
      })
      .join("");

    grid.querySelectorAll(".btn-phase4-open-detail").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".phase4-card[data-model-detail]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("button")) return;
        const mid = card.getAttribute("data-model-detail");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-auto").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando Auto 4-en-1 para '${mid}' (Barrido -> Tests -> CAM -> 16 Especialidades)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const modoEval = $("phase4-eval-profile")?.value || "auto";
          await api("/api/models/auto-calibrate", {
            method: "POST",
            body: JSON.stringify({
              modelo_id: mid,
              perfil: "rapido",
              nivel,
              modo_evaluacion: modoEval,
              modo_cam: "rapido",
              async: true,
            }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-cam").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando calibración adaptativa CAM para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          await api("/api/models/calibrate-cam", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, modo: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-specialties").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando test de 16 Especialidades para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const capa = nivel === "deep" ? "profunda" : "rapida";
          const temperaturas = (nivel === "standard" || nivel === "deep") ? [0.0, 0.1, 0.25, 0.4] : [0.1];
          await api("/api/models/evaluate-specialties", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, capa, temperaturas, async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-sweep").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando barrido real llama.cpp para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          await api("/api/models/sweep", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, perfil: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-calibrate").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando tests de '${mid}'...`, "info");
        try {
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const modoEval = $("phase4-eval-profile")?.value || "auto";
          await api("/api/models/calibrate-precision", {
            method: "POST",
            body: JSON.stringify({ modelos: [mid], async: true, nivel, modo_evaluacion: modoEval }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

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
        const conservarMap = winners.conservar_ids || {};
        const conservarList = Object.values(conservarMap);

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
        const winsLang = langWinId && m.id === langWinId;
        const winsCode = codeWinId && m.id === codeWinId;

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
        if (consEntry?.calidad_wins?.length && hasScores) {
          winnerReasons.push(`★ Mejor Calidad en: ${consEntry.calidad_wins.join(", ")}`);
        }
        if (consEntry?.rapido_wins?.length && hasScores) {
          winnerReasons.push(`⚡ Mejor Rápido+Bueno en: ${consEntry.rapido_wins.join(", ")}`);
        }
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

        const embSummaryTxt = hasScores
          ? buildEvalSummaryText([
              { label: "Top-1", val: desg.top1_pct, tier: classifyMetric5Tier(desg.top1_pct, "pct"), win: getMetricWinnerState(embWinners, "top1", desg.top1_pct) },
              { label: "Recall@3", val: desg.recall3_pct, tier: classifyMetric5Tier(desg.recall3_pct, "pct"), win: getMetricWinnerState(embWinners, "recall3", desg.recall3_pct) },
              { label: "MRR", val: desg.mrr_pct, tier: classifyMetric5Tier(desg.mrr_pct, "pct"), win: getMetricWinnerState(embWinners, "mrr", desg.mrr_pct) },
              { label: "Score General", val: scoreGen, tier: classifyMetric5Tier(scoreGen, "pct"), win: getMetricWinnerState(embWinners, "score", scoreGen) },
              { label: "Idioma", val: desg.idioma_pct, tier: classifyMetric5Tier(desg.idioma_pct, "pct"), win: getMetricWinnerState(embWinners, "idioma", desg.idioma_pct) },
              { label: "Código AST", val: desg.codigo_pct, tier: classifyMetric5Tier(desg.codigo_pct, "pct"), win: getMetricWinnerState(embWinners, "codigo", desg.codigo_pct) },
              { label: "Velocidad", val: desg.emb_por_s, tier: classifyMetric5Tier(desg.emb_por_s, "emb_s"), win: getMetricWinnerState(embWinners, "emb_s", desg.emb_por_s) },
            ])
          : "";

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
              <button type="button" class="btn btn-primary btn-sm btn-phase4-auto-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Embedding (RAG)">
                ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (2 en 1)"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
                ${hasScores ? "Repetir Tests de Embedding" : "Tests de Embedding"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
                Barrido llama.cpp
              </button>
            </div>
            <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-detail-emb" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll(".btn-phase4-open-detail").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".phase4-card[data-model-detail]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("button")) return;
        const mid = card.getAttribute("data-model-detail");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-detail-emb").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-auto-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando Auto 2-en-1 para '${mid}' (Barrido -> Tests Embedding)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          await api("/api/models/auto-calibrate", {
            method: "POST",
            body: JSON.stringify({
              modelo_id: mid,
              perfil: "rapido",
              nivel,
              async: true,
            }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-calibrate-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando tests RAG de '${mid}'...`, "info");
        try {
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          await api("/api/embeddings/calibrate", {
            method: "POST",
            body: JSON.stringify({ modelos: [mid], async: true, nivel }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-sweep-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando barrido llama-bench (-embd 1) de '${mid}'...`, "info");
        try {
          await api("/api/models/sweep", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, perfil: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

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
      $("ft-temp-label").textContent = Number(data.temperatura ?? 0.2).toFixed(2);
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

  function renderMetricsBar(metricas) {
    if (!metricas) return "";

    const prec = metricas.precision || {};
    let precPill = "";
    if (prec.modelo_pct != null) {
      const pVal = Number(prec.modelo_pct);
      const pCls = pVal >= 90 ? "prec-high" : pVal >= 70 ? "prec-mid" : "prec-low";
      const desg = prec.desglose || {};
      const desgParts = [];
      if (desg.json_pct != null) desgParts.push(`JSON: ${desg.json_pct}%`);
      if (desg.codigo_pct != null) desgParts.push(`Código: ${desg.codigo_pct}%`);
      if (desg.factual_pct != null) desgParts.push(`Datos: ${desg.factual_pct}%`);
      const desgTxt = desgParts.length ? ` (${desgParts.join(" · ")})` : "";
      const scoreTxt = prec.score_general != null ? ` · Score General: ${Number(prec.score_general).toFixed(1)}/100` : "";
      const warnIcon = prec.ajuste_fino_modificado ? ` <span class="badge badge-amber" title="${esc(prec.aviso_precision || "Ajuste fino modificado")}">!</span>` : "";
      precPill = `<span class="metric-item metric-pill ${pCls}" title="Precisión verificada en Fase 4${esc(desgTxt)}${esc(scoreTxt)}.">Precisión: <strong>${pVal.toFixed(1)}%</strong>${warnIcon}</span>`;
    } else {
      const mIdPrec = prec.modelo_id || metricas.modelo_id || "";
      precPill = `<button type="button" class="metric-item metric-pill metric-pill-action btn-calibrate-precision" data-model="${esc(mIdPrec)}" title="Ejecuta 3 pruebas rápidas (JSON, código Python y datos) para medir la precisión real de este modelo.">Precisión: <strong>Sin calibrar</strong> <span class="metric-cta">Medir ahora</span></button>`;
    }

    const row1 = [precPill];
    if ((prec.fuentes_citadas || 0) > 0) {
      const relTxt = prec.top_relevancia_rag != null ? ` (máx. relevancia ${Number(prec.top_relevancia_rag).toFixed(2)})` : "";
      row1.push(
        `<span class="metric-item metric-pill metric-pill-info" title="Fragmentos de tus documentos verificados y citados en esta respuesta${esc(relTxt)}.">Fuentes citadas: <strong>${fmtInt(prec.fuentes_citadas)}</strong></span>`
      );
    }

    const velEsc = Number(metricas.velocidad_generacion_tok_s ?? 0);
    const palPorSeg = Math.max(0, velEsc * 0.75);
    const velTier = classifyGenerativeSpeed(velEsc);
    const velTierBadge = velTier
      ? ` <span class="speed-tier-badge speed-tier-badge-sm ${velTier.cls}" title="${esc(velTier.desc)} (Umbrales iniciales propuestos para generación de texto, no estándares universales de la industria.)">${esc(velTier.label)}</span>`
      : "";
    row1.push(
      `<span class="metric-item" title="Velocidad a la que la IA escribe la respuesta (~0,75 palabras por token).">Escritura: <strong>${velEsc.toFixed(1)} tok/s</strong> <span class="metric-sub">(~${palPorSeg.toFixed(1)} pal/s)</span>${velTierBadge}</span>`
    );

    if (metricas.velocidad_prompt_tok_s != null && Number(metricas.velocidad_prompt_tok_s) > 0) {
      row1.push(
        `<span class="metric-item" title="Velocidad a la que la IA leyó tu pregunta y el contexto antes de responder.">Lectura: <strong>${Number(metricas.velocidad_prompt_tok_s).toFixed(0)} tok/s</strong></span>`
      );
    }

    const ttftHtml =
      metricas.ttft_s != null
        ? ` <span class="metric-sub">(1ª palabra: ${Number(metricas.ttft_s).toFixed(2)}s)</span>`
        : "";
    row1.push(
      `<span class="metric-item" title="Tiempo total hasta completar la respuesta.">Tiempo: <strong>${Number(metricas.tiempo_total_s ?? 0).toFixed(2)}s</strong>${ttftHtml}</span>`
    );

    if (metricas.rag) {
      row1.push(
        `<span class="metric-item" title="Tiempo que tardó GuarIdA en localizar fragmentos relevantes en tus archivos.">Búsqueda docs: <strong>${Number(metricas.rag.tiempo_busqueda_ms ?? 0).toFixed(1)} ms</strong></span>`
      );
    }

    const ctx = metricas.contexto || {};
    const enviado = Number(ctx.enviado_tokens ?? metricas.tokens_enviados_realmente ?? 0);
    const salida = Number(ctx.salida_tokens ?? metricas.tokens_generados ?? 0);
    const ahorrado = Number(ctx.ahorrado_tokens ?? 0);
    const ahorroPct = Number(ctx.ahorro_pct ?? 0);
    const ventanaReal = Number(ctx.ventana_real_modelo_tokens ?? 4096);
    const ocupado = Number(ctx.ocupado_tokens ?? (enviado + salida));
    const libre = Number(ctx.libre_tokens ?? Math.max(0, ventanaReal - ocupado));
    const usoPct = Number(ctx.uso_pct ?? Math.min(100, (ocupado / Math.max(1, ventanaReal)) * 100));

    const enviadoTip = `Tokens enviados al modelo en este turno (pregunta: ${fmtInt(ctx.mensaje_tokens ?? metricas.tokens_mensaje ?? 0)} + docs: ${fmtInt(ctx.rag_tokens ?? 0)} + historial/sistema) y tokens escritos.`;
    const ahorroTip = `Sin optimización habrías procesado ${fmtInt(ctx.sin_ahorro_tokens ?? enviado)} tokens. AST/docs: ${fmtInt(ctx.ahorrado_ast_tokens ?? 0)} tok · Dedup: ${fmtInt(ctx.ahorrado_dedup_kv_tokens ?? 0)} tok · Caché KV: ${fmtInt(ctx.reutilizado_kv_tokens ?? 0)} tok.`;
    const nativoTxt = ctx.ctx_nativo_modelo_tokens
      ? `. Límite máximo nativo del modelo: ${fmtInt(ctx.ctx_nativo_modelo_tokens)} tokens`
      : "";
    const realTip = `Memoria real activa del modelo: ${fmtInt(ventanaReal)} tokens (ocupados: ${fmtInt(ocupado)}, libres: ${fmtInt(libre)})${nativoTxt}.`;

    let ahorroPill = "";
    if (ahorrado > 0) {
      const origenAhorro =
        (ctx.ahorrado_ast_tokens || 0) > 0 && (ctx.reutilizado_kv_tokens || 0) > 0
          ? "AST + caché KV"
          : (ctx.ahorrado_ast_tokens || 0) > 0 || (ctx.ahorrado_dedup_kv_tokens || 0) > 0
            ? "recorte AST"
            : "caché KV";
      ahorroPill = `<span class="metric-item metric-pill metric-pill-save" title="${esc(ahorroTip)}">Ahorrado: <strong>${fmtInt(ahorrado)} tok (-${ahorroPct.toFixed(1)}%)</strong> <span class="metric-sub">(${origenAhorro})</span></span>`;
    } else if (!metricas.rag) {
      ahorroPill = `<span class="metric-item metric-pill metric-pill-muted" title="En el 1er turno sin proyecto no hay caché previa ni archivos que recortar.">Ahorrado: <strong>0 tok</strong> <span class="metric-sub">(1er turno sin proyecto)</span></span>`;
    } else {
      ahorroPill = `<span class="metric-item metric-pill metric-pill-muted" title="${esc(ahorroTip)}">Ahorrado: <strong>0 tok (0%)</strong></span>`;
    }

    const barCls = usoPct >= 90 ? "ctx-high" : usoPct >= 70 ? "ctx-warn" : "ctx-ok";
    const ctxRealItem = `
      <span class="metric-item metric-ctx-real" title="${esc(realTip)}">
        Contexto real del modelo: <strong>${fmtInt(ocupado)} / ${fmtInt(ventanaReal)} tok</strong>
        <span class="metric-sub">(${usoPct.toFixed(1)}% usado)</span>
        <span class="ctx-usage-track" aria-hidden="true">
          <span class="ctx-usage-fill ${barCls}" style="width:${Math.min(100, Math.max(0, usoPct)).toFixed(1)}%"></span>
        </span>
      </span>
    `;

    return `
      <div class="msg-metrics-bar">
        <div class="msg-metrics-row">${row1.join("")}</div>
        <div class="msg-metrics-row msg-metrics-row-ctx">
          <span class="metric-item" title="${esc(enviadoTip)}">Contexto enviado: <strong>${fmtInt(enviado)} tok</strong> <span class="metric-sub">(+ ${fmtInt(salida)} respuesta)</span></span>
          ${ahorroPill}
          ${ctxRealItem}
        </div>
      </div>
    `;
  }

  // --- Proyectos, Sesiones, Memoria y Chat ---

  function getExcludedFilesSet(projectId) {
    if (!projectId) return new Set();
    try {
      const raw = localStorage.getItem(`guarida_rag_excluded_${projectId}`);
      if (!raw) return new Set();
      const arr = JSON.parse(raw);
      return Array.isArray(arr) ? new Set(arr.map(String)) : new Set();
    } catch (_) {
      return new Set();
    }
  }

  function saveExcludedFilesSet(projectId, excludedSet) {
    if (!projectId) return;
    try {
      localStorage.setItem(
        `guarida_rag_excluded_${projectId}`,
        JSON.stringify(Array.from(excludedSet))
      );
    } catch (_) {}
  }

  function getSelectedFilesForProject(projectId) {
    if (!projectId) return [];
    const allFiles = state.projectFilesByProject[projectId] || [];
    const excluded = getExcludedFilesSet(projectId);
    return allFiles.filter((f) => !excluded.has(f));
  }

  function updateRagSelectionStatus() {
    const activo = state.projects.find((p) => p.id === state.activeProjectId);
    const countEl = $("files-selection-count");
    const toggleBtn = $("btn-toggle-all-files");
    const tagEl = $("composer-project-tag");
    const modeEl = $("rag-mode-select");
    const titleEl = $("notebook-title-display");
    if (!activo) {
      if (titleEl) titleEl.textContent = "Cuaderno sin título";
      if (countEl) countEl.textContent = "";
      if (toggleBtn) toggleBtn.textContent = "Ninguno";
      if (modeEl) {
        modeEl.value = "general";
        modeEl.disabled = true;
      }
      if (tagEl) {
        tagEl.textContent = "0 fuentes";
        tagEl.title = "RAG inactivo (modo general con pesos del modelo)";
      }
      return;
    }
    if (titleEl) titleEl.textContent = activo.nombre;
    const allFiles = state.projectFilesByProject[activo.id];
    if (!Array.isArray(allFiles)) {
      if (modeEl) {
        modeEl.disabled = false;
        modeEl.value = state.ragMode || "exclusivo";
      }
      const nDocs = Number(activo.documentos_count || 0);
      if (tagEl) tagEl.textContent = `${nDocs} ${nDocs === 1 ? "fuente" : "fuentes"}`;
      return;
    }
    const total = allFiles.length;
    const selectedCount = getSelectedFilesForProject(activo.id).length;
    if (countEl) {
      countEl.textContent = total > 0 ? `(${selectedCount}/${total})` : "";
    }
    if (toggleBtn) {
      toggleBtn.textContent = selectedCount === 0 ? "Todos" : "Ninguno";
      toggleBtn.disabled = total === 0;
    }
    const sinDocs = total === 0 || selectedCount === 0;
    if (modeEl) {
      modeEl.disabled = sinDocs;
      modeEl.value = sinDocs ? "general" : state.ragMode || "exclusivo";
    }
    const modoEfectivo = sinDocs ? "general" : state.ragMode || "exclusivo";
    if (tagEl) {
      const fWord = selectedCount === 1 ? "fuente" : "fuentes";
      if (modoEfectivo === "general") {
        tagEl.textContent = "0 fuentes";
        tagEl.title = "Modo General activo: responde solo con los pesos internos del LLM";
      } else if (modoEfectivo === "complementario") {
        tagEl.textContent = `${selectedCount} ${fWord} · orientativo`;
        tagEl.title = `Proyecto ${activo.nombre}: RAG complementario (${selectedCount}/${total})`;
      } else {
        tagEl.textContent = `${selectedCount} ${fWord}`;
        tagEl.title = `Proyecto ${activo.nombre}: RAG referencia exclusiva (${selectedCount}/${total})`;
      }
    }
  }

  function renderEmptyFilesState() {
    if ($("project-files-list")) {
      $("project-files-list").innerHTML = `
        <div class="sources-empty-state">
          <strong>Las fuentes guardadas aparecerán aquí</strong>
          <p>Añade archivos o carpetas arriba para hacer preguntas con citas exactas o conversa libremente.</p>
        </div>
      `;
    }
  }

  async function startEmptyNotebook() {
    state.activeProjectId = null;
    state.activeSessionId = null;
    $("active-session-pill").textContent = "Nueva sesión";
    $("chat-messages").innerHTML = "";
    $("chat-hero").classList.remove("hidden");
    renderProjects();
    renderEmptyFilesState();
    updateRagSelectionStatus();
    await Promise.all([loadSessions(), loadMemory()]);
  }

  async function loadSavedRagsList() {
    const drawer = $("saved-rags-drawer");
    if (!drawer) return;
    try {
      const data = await api("/api/rags/saved");
      const rags = data.rags || [];
      drawer.innerHTML = rags.length
        ? rags
            .map(
              (r) => `
                <div class="saved-rag-row">
                  <div class="saved-rag-info">
                    <span class="saved-rag-name" title="${esc(r.archivo)}">${esc(r.nombre)}</span>
                    <span class="saved-rag-meta">${r.documentos_count || 0} docs · ${r.chunks_count || 0} frag.</span>
                  </div>
                  <button type="button" class="btn btn-outline btn-xs" data-load-rag="${esc(r.archivo)}">Cargar</button>
                </div>
              `
            )
            .join("")
        : `<div class="muted-text">Aún no hay RAGs guardados.</div>`;

      drawer.querySelectorAll("[data-load-rag]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const archivo = btn.getAttribute("data-load-rag");
          if (!archivo) return;
          try {
            const res = await api("/api/rags/load", {
              method: "POST",
              body: JSON.stringify({ archivo }),
            });
            showToast(`RAG '${res.proyecto.nombre}' cargado al instante`, "ok");
            drawer.classList.add("hidden");
            await loadProjects();
            await selectProject(res.proyecto.id);
          } catch (err) {
            showToast(err.message, "err");
          }
        });
      });
    } catch (err) {
      drawer.innerHTML = `<div class="muted-text">${esc(err.message)}</div>`;
    }
  }

  async function loadProjects() {
    const data = await api("/api/projects");
    state.projects = data.proyectos || [];
    if (!state.activeProjectId && state.projects.length && !state.startedEmptyNotebook) {
      state.activeProjectId = state.projects[0].id;
    }
    renderProjects();
    if (state.activeProjectId) {
      await loadProjectFilesAndAst(state.activeProjectId);
    } else {
      renderEmptyFilesState();
      updateRagSelectionStatus();
    }
  }

  function renderProjects() {
    const list = $("projects-list");
    if (!list) return;
    if (!state.projects.length) {
      list.innerHTML = `<div class="muted-text">Aún no hay cuadernos creados.</div>`;
      $("active-context-badge").textContent = "Sin proyecto activo";
      updateRagSelectionStatus();
      return;
    }

    list.innerHTML = state.projects
      .map((p) => {
        const active = p.id === state.activeProjectId ? "active" : "";
        return `
          <div class="list-card ${active}" data-project-id="${esc(p.id)}">
            <div class="list-card-top">
              <span>${esc(p.nombre)}</span>
              <span class="panel-actions">
                <span class="badge badge-indigo">${p.documentos_count ?? 0} docs</span>
                <button type="button" class="card-delete-btn" data-delete-project="${esc(p.id)}" title="Eliminar cuaderno">&#10005;</button>
              </span>
            </div>
            <div class="list-card-sub" title="${esc(p.ruta_directorio)}">${esc(p.ruta_directorio)}</div>
          </div>
        `;
      })
      .join("");

    list.querySelectorAll("[data-project-id]").forEach((el) => {
      el.addEventListener("click", () => {
        state.startedEmptyNotebook = false;
        selectProject(el.getAttribute("data-project-id"));
      });
    });

    list.querySelectorAll("[data-delete-project]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const pid = btn.getAttribute("data-delete-project");
        if (!pid) return;
        try {
          await api("/api/projects", { method: "DELETE", body: JSON.stringify({ proyecto_id: pid }) });
          if (state.activeProjectId === pid) {
            state.activeProjectId = null;
          }
          showToast("Cuaderno eliminado", "ok");
          await loadProjects();
        } catch (err) {
          showToast(err.message, "err");
        }
      });
    });

    const activo = state.projects.find((p) => p.id === state.activeProjectId);
    if (activo) {
      $("active-context-badge").textContent = `Proyecto: ${activo.nombre}`;
      updateRagSelectionStatus();
    } else {
      $("active-context-badge").textContent = "Cuaderno vacío (sin RAG)";
      updateRagSelectionStatus();
    }
    renderAstProjectsSelect();
  }

  function renderAstProjectsSelect() {
    const sel = $("ast-project-select");
    if (!sel) return;
    if (!state.projects.length) {
      sel.innerHTML = `<option value="">Sin proyecto indexado</option>`;
      return;
    }
    sel.innerHTML = state.projects
      .map((p) => `<option value="${esc(p.id)}">${esc(p.nombre)} (${p.documentos_count ?? 0} docs)</option>`)
      .join("");
    if (state.activeProjectId) {
      sel.value = String(state.activeProjectId);
    }
  }

  function renderAstEmptyProjectState() {
    if ($("ast-nodes-count")) $("ast-nodes-count").textContent = "0";
    if ($("ast-edges-count")) $("ast-edges-count").textContent = "0";
    if ($("ast-nodes-container")) {
      $("ast-nodes-container").innerHTML = `
        <div class="muted-text">
          Aún no hay ningún proyecto indexado. Añade una carpeta en la <strong>Fase 4 (Chat)</strong> para explorar su grafo AST aquí.
          <div style="margin-top:8px;"><button type="button" class="btn btn-outline btn-xs" id="btn-ast-goto-phase8">Ir a Fase 4 (Chat)</button></div>
        </div>
      `;
      $("btn-ast-goto-phase8")?.addEventListener("click", () => {
        openPhase(4);
        switchPhase4SubTab("chat");
      });
    }
    if ($("ast-expansion-container")) {
      $("ast-expansion-container").innerHTML = `<div class="muted-text">Selecciona un proyecto y un nodo AST para expandir dependencias en 2 saltos.</div>`;
    }
  }

  async function selectProject(projectId) {
    state.activeProjectId = projectId;
    renderProjects();
    await Promise.all([loadProjectFilesAndAst(projectId), loadSessions(), loadMemory()]);
  }

  async function loadProjectFilesAndAst(projectId, semilla = "") {
    const qs = new URLSearchParams({ proyecto_id: projectId });
    if (semilla) qs.set("semilla", semilla);
    const data = await api(`/api/projects/files?${qs.toString()}`);
    state.astData = data;

    const archivos = data.documentos || [];
    state.projectFilesByProject[projectId] = archivos.map((d) => d.ruta_relativa);
    const excluded = getExcludedFilesSet(projectId);
    if ($("project-files-list")) {
      $("project-files-list").innerHTML = archivos.length
        ? archivos
            .map((d) => {
              const checked = !excluded.has(d.ruta_relativa);
              return `
                <label class="file-row file-row-selectable ${checked ? "" : "is-unselected"}" title="${esc(d.ruta_relativa)}">
                  <span class="file-row-left">
                    <input type="checkbox" class="file-selector-cb" data-file-path="${esc(d.ruta_relativa)}" ${checked ? "checked" : ""} />
                    <span class="file-name">${esc(d.ruta_relativa)}</span>
                  </span>
                  <span class="panel-actions">
                    <span class="badge badge-muted">${d.nodos_ast_count || 0} AST</span>
                    <button type="button" class="file-delete-btn" data-delete-file="${esc(d.ruta_relativa)}" title="Eliminar archivo del RAG">&#10005;</button>
                  </span>
                </label>
              `;
            })
            .join("")
        : `
            <div class="sources-empty-state">
              <strong>Las fuentes guardadas aparecerán aquí</strong>
              <p>Añade archivos o carpetas arriba para hacer preguntas con citas exactas o conversa libremente.</p>
            </div>
          `;

      $("project-files-list").querySelectorAll(".file-delete-btn").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          const rel = btn.getAttribute("data-delete-file");
          if (!rel) return;
          try {
            await api("/api/projects/files", {
              method: "DELETE",
              body: JSON.stringify({ proyecto_id: projectId, ruta_relativa: rel }),
            });
            const excl = getExcludedFilesSet(projectId);
            if (excl.delete(rel)) saveExcludedFilesSet(projectId, excl);
            showToast(`Archivo '${rel}' eliminado del RAG`, "ok");
            await loadProjects();
          } catch (err) {
            showToast(err.message, "err");
          }
        });
      });

      $("project-files-list").querySelectorAll(".file-selector-cb").forEach((cb) => {
        cb.addEventListener("change", () => {
          const path = cb.getAttribute("data-file-path");
          if (!path) return;
          const excl = getExcludedFilesSet(projectId);
          if (cb.checked) {
            excl.delete(path);
            cb.closest(".file-row")?.classList.remove("is-unselected");
          } else {
            excl.add(path);
            cb.closest(".file-row")?.classList.add("is-unselected");
          }
          saveExcludedFilesSet(projectId, excl);
          updateRagSelectionStatus();
        });
      });
    }
    updateRagSelectionStatus();

    const nodos = data.nodos_ast || [];
    const exp = data.expansion || [];
    const rels = data.relaciones_ast || [];
    if ($("ast-nodes-count")) $("ast-nodes-count").textContent = String(nodos.length);
    if ($("ast-edges-count")) $("ast-edges-count").textContent = String(exp.length || rels.length);

    if ($("ast-nodes-container")) {
      $("ast-nodes-container").innerHTML = nodos.length
        ? nodos
            .slice(0, 120)
            .map(
              (n) => `
                <div class="list-card" data-seed-node="${esc(n.id_nodo)}">
                  <div class="list-card-top">
                    <span>${esc(n.nombre)}</span>
                    <span class="badge badge-cyan">${esc(n.tipo)}</span>
                  </div>
                  <div class="list-card-sub">${esc(n.ruta_archivo)}:${n.linea_inicio}-${n.linea_fin}</div>
                </div>
              `
            )
            .join("")
        : `<div class="muted-text">No hay nodos AST en este proyecto.</div>`;

      $("ast-nodes-container").querySelectorAll("[data-seed-node]").forEach((el) => {
        el.addEventListener("click", () => {
          const id = el.getAttribute("data-seed-node");
          $("ast-seed-input").value = id;
          loadProjectFilesAndAst(projectId, id);
        });
      });
    }

    const listaRel = exp.length ? exp : rels;
    if ($("ast-expansion-container")) {
      $("ast-expansion-container").innerHTML = listaRel.length
        ? listaRel
            .slice(0, 120)
            .map((r) => {
              if (r.profundidad != null) {
                return `
                  <div class="list-card">
                    <div class="list-card-top">
                      <span>${esc(r.nombre)}</span>
                      <span class="badge badge-indigo">Hop ${r.profundidad}</span>
                    </div>
                    <div class="list-card-sub">${esc(r.relaciones || "")} · ${esc(r.ruta_archivo)}:${r.linea_inicio}</div>
                  </div>
                `;
              }
              return `
                <div class="list-card">
                  <div class="list-card-top">
                    <span>${esc(r.origen_id)}</span>
                    <span class="badge badge-muted">${esc(r.tipo_relacion)}</span>
                  </div>
                  <div class="list-card-sub">&rarr; ${esc(r.destino_id)}</div>
                </div>
              `;
            })
            .join("")
        : `<div class="muted-text">Selecciona un nodo AST o introduce un símbolo semilla.</div>`;
    }
  }

  async function loadSessions() {
    const qs = state.activeProjectId
      ? `?proyecto_id=${encodeURIComponent(state.activeProjectId)}`
      : "";
    const data = await api(`/api/sessions${qs}`);
    state.sessions = data.sesiones || [];

    const list = $("sessions-list");
    if (!list) return;
    list.innerHTML = state.sessions.length
      ? state.sessions
          .map((s) => {
            const act = s.id === state.activeSessionId ? "active" : "";
            return `
              <div class="list-card ${act}" data-session-id="${esc(s.id)}">
                <div class="list-card-top">
                  <span>${esc(s.titulo || "Sesión " + s.id)}</span>
                  <span class="panel-actions">
                    <span class="badge">${esc(s.modelo_id || "local")}</span>
                    <button type="button" class="card-delete-btn" data-delete-session="${esc(s.id)}" title="Eliminar chat del historial">&#10005;</button>
                  </span>
                </div>
                <div class="list-card-sub">ID ${esc(s.id)}</div>
              </div>
            `;
          })
          .join("")
      : `<div class="muted-text">Pulsa <strong>+ Nuevo chat</strong> o envía un mensaje.</div>`;

    list.querySelectorAll("[data-session-id]").forEach((el) => {
      el.addEventListener("click", () => openSession(el.getAttribute("data-session-id")));
    });

    list.querySelectorAll("[data-delete-session]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const sid = btn.getAttribute("data-delete-session");
        if (!sid) return;
        try {
          await api("/api/sessions", { method: "DELETE", body: JSON.stringify({ sesion_id: sid }) });
          if (state.activeSessionId === sid) {
            state.activeSessionId = null;
            $("active-session-pill").textContent = "Nueva sesión";
            $("chat-messages").innerHTML = "";
            $("chat-hero").classList.remove("hidden");
          }
          showToast("Chat eliminado del historial", "ok");
          await loadSessions();
        } catch (err) {
          showToast(err.message, "err");
        }
      });
    });
  }

  async function openSession(sessionId) {
    state.activeSessionId = sessionId;
    $("active-session-pill").textContent = `Sesión: ${sessionId}`;
    const data = await api(`/api/sessions/messages?sesion_id=${encodeURIComponent(sessionId)}`);
    const msgs = data.mensajes || [];
    $("chat-messages").innerHTML = "";
    if (msgs.length) {
      $("chat-hero").classList.add("hidden");
      for (const m of msgs) {
        appendChatMessage(m.rol, m.contenido, m.fuentes || [], null);
      }
    } else {
      $("chat-hero").classList.remove("hidden");
    }
    renderSessionsHighlight();
    await loadMemory();
  }

  function renderSessionsHighlight() {
    document.querySelectorAll("[data-session-id]").forEach((el) => {
      el.classList.toggle("active", el.getAttribute("data-session-id") === state.activeSessionId);
    });
  }

  function appendChatMessage(role, content, fuentes = [], metricas = null) {
    $("chat-hero").classList.add("hidden");
    const cont = $("chat-messages");
    const card = document.createElement("article");
    card.className = `msg-card ${role === "user" ? "msg-user" : "msg-assistant"}`;

    const label = role === "user" ? "USUARIO" : "ASISTENTE GUARIDA";
    let fuentesHtml = "";
    if (Array.isArray(fuentes) && fuentes.length) {
      const items = fuentes
        .map((f) => {
          const nom = f.nombre || f.seccion || "";
          const score = f.relevancia != null ? Number(f.relevancia).toFixed(2) : "--";
          return `
            <div class="source-item">
              <span>${esc(f.archivo || "")}:${esc(f.lineas || "")} ${nom ? "(" + esc(nom) + ")" : ""}</span>
              <span class="badge badge-cyan">Relevancia ${score}</span>
            </div>
          `;
        })
        .join("");
      fuentesHtml = `
        <details class="sources-details">
          <summary>Fuentes verificadas (${fuentes.length})</summary>
          ${items}
        </details>
      `;
    }

    const metricsHtml = metricas ? renderMetricsBar(metricas) : "";

    card.innerHTML = `
      <div class="msg-header"><span>${label}</span></div>
      <div class="msg-body">${renderMarkdown(content)}</div>
      ${fuentesHtml}
      ${metricsHtml}
    `;

    card.querySelectorAll(".btn-copy-code").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pre = btn.closest(".code-block-wrap").querySelector("code");
        navigator.clipboard?.writeText(pre.textContent || "");
        btn.textContent = "Copiado";
        setTimeout(() => { btn.textContent = "Copiar"; }, 1400);
      });
    });

    card.querySelectorAll(".btn-calibrate-precision").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model") || "";
        const origHtml = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `Precisión: <strong>Midiendo...</strong>`;
        showToast("Ejecutando 3 pruebas rápidas de precisión (JSON, código y datos)...", "info");
        try {
          const res = await api("/api/models/calibrate-precision", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid || null }),
          });
          const pVal = Number(res.precision_pct ?? 0);
          const pCls = pVal >= 90 ? "prec-high" : pVal >= 70 ? "prec-mid" : "prec-low";
          const desg = res.desglose || {};
          const desgParts = [];
          if (desg.json_pct != null) desgParts.push(`JSON: ${desg.json_pct}%`);
          if (desg.codigo_pct != null) desgParts.push(`Código: ${desg.codigo_pct}%`);
          if (desg.factual_pct != null) desgParts.push(`Datos: ${desg.factual_pct}%`);
          const desgTxt = desgParts.length ? ` (${desgParts.join(" · ")})` : "";
          const tipCal = `Precisión verificada en pruebas reales${desgTxt}.`;

          $("chat-messages").querySelectorAll(".btn-calibrate-precision").forEach((b) => {
            if (!mid || b.getAttribute("data-model") === mid) {
              const span = document.createElement("span");
              span.className = `metric-item metric-pill ${pCls}`;
              span.title = tipCal;
              span.innerHTML = `Precisión: <strong>${pVal.toFixed(1)}%</strong>`;
              b.replaceWith(span);
            }
          });
          showToast(`Precisión medida para '${res.modelo_id}': ${pVal.toFixed(1)}%`, "ok");
          loadCatalog();
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = origHtml;
          showToast(err.message || "Error al calibrar precisión", "err");
        }
      });
    });

    cont.appendChild(card);
    scrollChatBottom();
    return card;
  }

  function updateRagInspector(rag) {
    if (!rag) return;
    $("rag-speed-badge").textContent = `${Number(rag.tiempo_busqueda_ms ?? 0).toFixed(1)} ms`;
    $("rag-speed-badge").className = "badge badge-cyan";
    $("rag-eval").textContent = String(rag.fragmentos_evaluados ?? 0);
    $("rag-cited").textContent = String(rag.fragmentos_citados ?? 0);
    $("rag-score").textContent = rag.top_score != null ? Number(rag.top_score).toFixed(2) : "--";
    $("rag-tokens").textContent = String(rag.tokens_contexto ?? 0);
    const files = rag.ficheros_consultados || [];
    $("rag-files-chips").innerHTML = files.map((f) => `<span class="badge">${esc(f)}</span>`).join("");
  }

  function scrollChatBottom() {
    const sc = $("chat-scroll");
    if (sc) sc.scrollTop = sc.scrollHeight;
  }

  async function loadMemory() {
    const inc = $("chk-show-superseded")?.checked;
    const qs = new URLSearchParams();
    if (state.activeProjectId) qs.set("proyecto_id", state.activeProjectId);
    if (state.activeSessionId) qs.set("sesion_id", state.activeSessionId);
    if (inc) qs.set("incluir_superseded", "1");

    const data = await api(`/api/memory?${qs.toString()}`);
    state.memory = data.hechos || [];
    const activos = state.memory.filter((h) => h.estado !== "superseded");
    $("mem-count-badge").textContent = String(activos.length);

    if ($("sidebar-memory-list")) {
      $("sidebar-memory-list").innerHTML = state.memory.length
        ? state.memory
            .map((h) => {
              const sup = h.estado === "superseded";
              return `
                <div class="list-card">
                  <div class="list-card-top">
                    <span>#${h.id} ${esc(h.sujeto)}</span>
                    <span class="badge ${sup ? "badge-amber" : "badge-emerald"}">${sup ? "SUPERSEDED" : "ACTIVO"}</span>
                  </div>
                  <div class="list-card-sub">${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div>
                </div>
              `;
            })
            .join("")
        : `<div class="muted-text">No hay hechos guardados aún.</div>`;
    }

    $("inspector-memory-list").innerHTML = activos.length
      ? activos.slice(0, 12).map((h) => `<div class="mem-pill">${esc(h.sujeto)} · ${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div>`).join("")
      : `<div class="muted-text">Sin hechos activos.</div>`;
  }

  async function startEngine(modeloId, motorEmbId = null) {
    if (!modeloId) return;
    showToast(`Activando modelo '${modeloId}'...`, "info");
    try {
      await api("/api/server/start", {
        method: "POST",
        body: JSON.stringify({ modelo_id: modeloId, motor_emb_id: motorEmbId }),
      });
      showToast(`Modelo '${modeloId}' listo`, "ok");
      await Promise.all([refreshStatus(), loadCatalog()]);
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  function renderChatQueue() {
    const bar = $("chat-queue-bar");
    if (!bar) return;
    const cola = state.chatQueue || [];
    if (!cola.length) {
      bar.classList.add("hidden");
      bar.innerHTML = "";
      return;
    }
    bar.classList.remove("hidden");
    bar.innerHTML = `<span class="meta-label">En cola (${cola.length}):</span>`;
    cola.forEach((item, idx) => {
      const chip = document.createElement("span");
      chip.className = "queue-chip";
      const preview = item.mensaje.length > 36 ? item.mensaje.slice(0, 36) + "…" : item.mensaje;
      chip.innerHTML = `<span title="${esc(item.mensaje)}">${esc(preview)}</span>`;
      const btnDel = document.createElement("button");
      btnDel.type = "button";
      btnDel.title = "Quitar de la cola";
      btnDel.textContent = "×";
      btnDel.addEventListener("click", () => {
        state.chatQueue.splice(idx, 1);
        renderChatQueue();
      });
      chip.appendChild(btnDel);
      bar.appendChild(chip);
    });
    if (!state.sending && cola.length > 0) {
      const btnSendNow = document.createElement("button");
      btnSendNow.type = "button";
      btnSendNow.className = "btn btn-primary btn-xs";
      btnSendNow.textContent = "▶ Enviar ahora";
      btnSendNow.title = "Enviar el siguiente mensaje de la cola";
      btnSendNow.addEventListener("click", () => {
        if (state.sending || !state.chatQueue || !state.chatQueue.length) return;
        const siguiente = state.chatQueue.shift();
        renderChatQueue();
        if (siguiente) sendChatMessage(siguiente.mensaje, siguiente);
      });
      bar.appendChild(btnSendNow);
    }
    const btnClear = document.createElement("button");
    btnClear.type = "button";
    btnClear.className = "btn btn-ghost btn-xs";
    btnClear.textContent = "Vaciar cola";
    btnClear.addEventListener("click", () => {
      state.chatQueue = [];
      renderChatQueue();
    });
    bar.appendChild(btnClear);
  }

  function stopCurrentChat() {
    if (state.chatAbortController) {
      state.chatAbortController.abort();
      state.chatAbortController = null;
      showToast("Generación detenida por el usuario.", "info");
    }
  }

  async function sendChatMessage(text, optsOverride = null) {
    const msg = (text || "").trim();
    if (!msg) return;

    const sel = $("pair-select");
    const opt = sel?.selectedOptions?.[0];
    const embId = opt ? opt.getAttribute("data-emb") : null;
    const itemPayload = optsOverride || {
      mensaje: msg,
      sesion_id: state.activeSessionId,
      proyecto_id: state.activeProjectId,
      modelo_id: sel?.value || null,
      motor_emb_id: embId,
      archivos_seleccionados: state.activeProjectId
        ? getSelectedFilesForProject(state.activeProjectId)
        : null,
      modo_rag: $("rag-mode-select")?.value || state.ragMode || "exclusivo",
      autorizar_internet: Boolean($("chk-web-search")?.checked),
    };

    if (state.sending) {
      state.chatQueue = state.chatQueue || [];
      state.chatQueue.push(itemPayload);
      renderChatQueue();
      showToast(`Consulta añadida a la cola (${state.chatQueue.length}).`, "info");
      return;
    }

    if (!optsOverride && state.chatQueue && state.chatQueue.length > 0) {
      state.chatQueue.push(itemPayload);
      const primero = state.chatQueue.shift();
      renderChatQueue();
      if (primero) {
        return sendChatMessage(primero.mensaje, primero);
      }
    }

    state.sending = true;
    const abortCtrl = new AbortController();
    state.chatAbortController = abortCtrl;
    $("btn-stop-chat")?.classList.remove("hidden");
    $("btn-send-chat").title = "Encolar otra consulta mientras genera";
    appendChatMessage("user", msg, [], null);

    const payloadChat = {
      ...itemPayload,
      sesion_id: state.activeSessionId || itemPayload.sesion_id,
    };

    let cardLive = null;
    let acum = "";
    let detenidoPorUsuario = false;

    try {
      let res = null;
      const respStream = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payloadChat),
        signal: abortCtrl.signal,
      });

      const ct = respStream.headers.get("content-type") || "";
      if (respStream.ok && ct.includes("text/event-stream") && respStream.body) {
        cardLive = appendChatMessage("assistant", "...", [], null);
        const bodyLive = cardLive.querySelector(".msg-body");
        const reader = respStream.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const partes = buffer.split("\n\n");
          buffer = partes.pop() || "";
          for (const bloque of partes) {
            const linea = bloque.split("\n").find((l) => l.startsWith("data:"));
            if (!linea) continue;
            let ev = null;
            try {
              ev = JSON.parse(linea.slice(5).trim());
            } catch (_) {
              continue;
            }
            if (ev.tipo === "delta") {
              acum += ev.texto || "";
              bodyLive.innerHTML = renderMarkdown(acum);
              scrollChatBottom();
            } else if (ev.tipo === "fin") {
              res = ev.payload;
            } else if (ev.tipo === "error") {
              throw new Error(ev.error || "Error en streaming");
            }
          }
        }
        cardLive.remove();
        cardLive = null;
        if (!res) res = { respuesta: acum, fuentes: [], metricas: null };
      } else {
        res = await api("/api/chat", {
          method: "POST",
          body: JSON.stringify(payloadChat),
        });
      }

      if (res.sesion_id && res.sesion_id !== state.activeSessionId) {
        state.activeSessionId = res.sesion_id;
        $("active-session-pill").textContent = `Sesión: ${res.sesion_id}`;
      }

      const cardMsg = appendChatMessage("assistant", res.respuesta || "", res.fuentes || [], res.metricas || null);
      if (Array.isArray(res.solicitudes_so_pendientes) && res.solicitudes_so_pendientes.length) {
        renderOsPermissionsBar(res.solicitudes_so_pendientes);
      } else {
        refreshOsPermissions();
      }
      if (res.requiere_confirmacion_web_insegura && cardMsg) {
        const actionsBox = document.createElement("div");
        actionsBox.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;";
        const btnAllow = document.createElement("button");
        btnAllow.type = "button";
        btnAllow.className = "btn btn-outline btn-xs";
        btnAllow.textContent = "Autorizar fuentes no verificadas (bajo mi responsabilidad)";
        btnAllow.addEventListener("click", () => {
          actionsBox.remove();
          sendChatMessage(res.consulta_web_original || msg, {
            ...payloadChat,
            mensaje: res.consulta_web_original || msg,
            autorizar_internet: true,
            permitir_fuentes_no_verificadas: true,
          });
        });
        const btnCancel = document.createElement("button");
        btnCancel.type = "button";
        btnCancel.className = "btn btn-ghost btn-xs";
        btnCancel.textContent = "Cancelar";
        btnCancel.addEventListener("click", () => {
          actionsBox.remove();
          showToast("Búsqueda insegura cancelada. Solo fuentes verificadas.", "info");
        });
        actionsBox.appendChild(btnAllow);
        actionsBox.appendChild(btnCancel);
        cardMsg.appendChild(actionsBox);
      }
      if (res.metricas && res.metricas.rag) updateRagInspector(res.metricas.rag);
      if (res.hechos_detectados && res.hechos_detectados.length) {
        showToast(`${res.hechos_detectados.length} hecho(s) guardado(s) en memoria`, "ok");
      }
      if (res.redacciones_privacidad > 0) {
        showToast(`Privacidad: ${res.redacciones_privacidad} dato(s) sanitizado(s)`, "info");
      }

      await Promise.all([loadSessions(), loadMemory(), refreshStatus()]);
    } catch (err) {
      if (cardLive) {
        cardLive.remove();
        cardLive = null;
      }
      if (err && err.name === "AbortError") {
        detenidoPorUsuario = true;
        const parcial = (acum || "").trim();
        const txtStop = parcial
          ? `${parcial}\n\n*[Generación detenida por el usuario]*`
          : "*[Generación detenida por el usuario]*";
        appendChatMessage("assistant", txtStop, [], null);
      } else {
        const msgErr =
          err && /failed to fetch/i.test(String(err.message || ""))
            ? "Sin conexión con el servidor web de GuarIdA. Recarga la página."
            : err.message;
        appendChatMessage("assistant", `**[Error de inferencia]:** ${msgErr}`, [], null);
        showToast(msgErr, "err");
      }
    } finally {
      state.sending = false;
      state.chatAbortController = null;
      $("btn-stop-chat")?.classList.add("hidden");
      $("btn-send-chat").title = "Enviar mensaje (o encolar si está generando)";
      if (!detenidoPorUsuario && state.chatQueue && state.chatQueue.length > 0) {
        const siguiente = state.chatQueue.shift();
        renderChatQueue();
        if (siguiente) {
          setTimeout(() => sendChatMessage(siguiente.mensaje, siguiente), 30);
        }
      } else {
        renderChatQueue();
      }
    }
  }

  async function pickNativePath(modo) {
    try {
      const res = await api("/api/fs/pick", {
        method: "POST",
        body: JSON.stringify({ modo }),
      });
      if (res.cancelado || !res.ok) return;

      if (modo === "files" && Array.isArray(res.archivos_rutas) && res.archivos_rutas.length) {
        if (state.activeProjectId) {
          const added = await api("/api/projects/files/add", {
            method: "POST",
            body: JSON.stringify({
              proyecto_id: state.activeProjectId,
              archivos: res.archivos_rutas,
            }),
          });
          showToast(`Añadido(s) ${added.archivos_anadidos} archivo(s) al RAG actual`, "ok");
          await loadProjects();
          return;
        }
        const created = await api("/api/projects/from-files", {
          method: "POST",
          body: JSON.stringify({
            nombre: res.nombre_sugerido || "Cuaderno",
            archivos: res.archivos_rutas,
          }),
        });
        state.startedEmptyNotebook = false;
        showToast(`'${created.proyecto.nombre}' indexado correctamente`, "ok");
        await loadProjects();
        await selectProject(created.proyecto.id);
        return;
      }

      const created = await api("/api/projects", {
        method: "POST",
        body: JSON.stringify({
          nombre: res.nombre_sugerido || "Proyecto",
          ruta_directorio: res.ruta,
          descripcion: modo === "files" ? `Archivos: ${(res.archivos || []).join(", ")}` : "",
        }),
      });
      state.startedEmptyNotebook = false;
      showToast(`'${created.proyecto.nombre}' indexado correctamente`, "ok");
      await loadProjects();
      await selectProject(created.proyecto.id);
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  function wireActions() {
    document.querySelectorAll("[data-complete-phase]").forEach((btn) => {
      btn.addEventListener("click", () => {
        completePhase(Number(btn.getAttribute("data-complete-phase")));
      });
    });
    document.querySelectorAll("[data-go-phase]").forEach((btn) => {
      btn.addEventListener("click", () => {
        openPhase(Number(btn.getAttribute("data-go-phase")), false);
      });
    });

    $("btn-phase4-tab-chat")?.addEventListener("click", () => switchPhase4SubTab("chat"));
    $("btn-phase4-tab-ide")?.addEventListener("click", () => switchPhase4SubTab("ide"));

    $("btn-toggle-phases")?.addEventListener("click", () => {
      if (state.currentPhase === 4) {
        const faseCfg = state.lastConfigPhase && state.lastConfigPhase !== 4
          ? state.lastConfigPhase
          : (state.book?.fase_actual && state.book.fase_actual !== 4 ? state.book.fase_actual : 1);
        openPhase(faseCfg, true);
        setPhasesRailVisible(true);
      } else {
        openPhase(4, true, true);
        setPhasesRailVisible(false);
      }
    });

    $("btn-toggle-left-rail")?.addEventListener("click", () => {
      const rail = $("book-rail") || document.querySelector(".book-rail");
      const nextVisible = rail ? rail.classList.contains("hidden") : true;
      setPhasesRailVisible(nextVisible);
    });

    $("btn-collapse-left-rail")?.addEventListener("click", () => {
      setPhasesRailVisible(false);
    });

    $("phase6-sort-select")?.addEventListener("change", () => {
      state.discardColSort = { key: null, dir: "desc" };
      renderPhase6ArchiveTable(true);
    });
    $("btn-phase6-reset-cols")?.addEventListener("click", () => {
      state.discardColsOrder = [...DISCARD_COLS_DEFAULT];
      saveDiscardColsOrder(state.discardColsOrder);
      state.discardColSort = { key: null, dir: "desc" };
      state.discardColFilters = { modelo: "", calidad: "", velocidad: "", config: "", recomendacion: "", estado: "" };
      renderPhase6ArchiveTable(true);
    });
    $("btn-toggle-activity")?.addEventListener("click", async () => {
      const panel = $("right-activity-panel");
      const opening = panel ? panel.classList.contains("hidden") : true;
      setRightActivityVisible(opening, true);
      if (opening) {
        try {
          const calData = await api("/api/calibration/progress");
          renderCalibrationBanner(calData);
        } catch (_) {}
      }
    });

    $("btn-collapse-right-panel")?.addEventListener("click", () => {
      setRightActivityVisible(false, true);
    });

    function toggleAssistantPanel(forceVisible) {
      const box = $("phase-copilot-box");
      const body = $("phase-copilot-body");
      const btnTop = $("btn-toggle-assistant");
      if (!box) return;
      const shouldShow = typeof forceVisible === "boolean"
        ? forceVisible
        : box.classList.contains("hidden");
      box.classList.toggle("hidden", !shouldShow);
      if (shouldShow && body) {
        body.classList.remove("hidden");
      }
      if (btnTop) {
        btnTop.classList.toggle("active", shouldShow);
      }
      if (shouldShow) {
        $("phase-copilot-input")?.focus();
      }
    }

    $("btn-toggle-assistant")?.addEventListener("click", () => {
      toggleAssistantPanel();
    });

    $("btn-toggle-copilot")?.addEventListener("click", () => {
      toggleAssistantPanel(false);
    });

    initWorkbenchSplitters();

    $("btn-toggle-theme")?.addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });

    $("btn-collapse-sources")?.addEventListener("click", () => {
      $("chat-sidebar")?.classList.add("hidden");
      $("btn-expand-sources")?.classList.remove("hidden");
    });

    $("btn-expand-sources")?.addEventListener("click", () => {
      $("chat-sidebar")?.classList.remove("hidden");
      $("btn-expand-sources")?.classList.add("hidden");
    });

    $("btn-toggle-composer-tools")?.addEventListener("click", () => {
      const drawer = $("composer-tools-drawer");
      if (!drawer) return;
      const hidden = drawer.classList.toggle("hidden");
      $("btn-toggle-composer-tools")?.classList.toggle("active", !hidden);
    });

    $("btn-top-new-notebook")?.addEventListener("click", async () => {
      if (!document.body.classList.contains("workspace-clean-mode")) {
        setPhasesRailVisible(false);
        openPhase(8, true, true);
      }
      state.startedEmptyNotebook = true;
      await startEmptyNotebook();
      showToast("Cuaderno nuevo con RAG vacío listo", "info");
    });

    $("btn-save-rag")?.addEventListener("click", async () => {
      if (!state.activeProjectId) {
        showToast("Selecciona o añade archivos a un cuaderno antes de guardar su RAG.", "info");
        return;
      }
      try {
        const res = await api("/api/rags/save", {
          method: "POST",
          body: JSON.stringify({ proyecto_id: state.activeProjectId }),
        });
        showToast(`RAG guardado: ${res.archivo} (${res.documentos_count} docs)`, "ok");
        const drawer = $("saved-rags-drawer");
        if (drawer && !drawer.classList.contains("hidden")) {
          await loadSavedRagsList();
        }
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-toggle-load-rag")?.addEventListener("click", async () => {
      const drawer = $("saved-rags-drawer");
      if (!drawer) return;
      const hidden = drawer.classList.toggle("hidden");
      if (!hidden) {
        await loadSavedRagsList();
      }
    });

    function renderFeedbackPreviews() {
      const box = $("fb-previews");
      if (!box) return;
      box.innerHTML = state.feedbackScreenshots
        .map(
          (cap, idx) => `
            <div class="fb-preview-item" title="${esc(cap.nombre)}">
              <img src="${esc(cap.data_url)}" alt="${esc(cap.nombre)}" />
              <button type="button" class="fb-preview-remove" data-rm-cap="${idx}" title="Quitar captura">&#10005;</button>
            </div>
          `
        )
        .join("");
      box.querySelectorAll("[data-rm-cap]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-rm-cap"));
          state.feedbackScreenshots.splice(idx, 1);
          renderFeedbackPreviews();
        });
      });
    }

    function addFeedbackImageFile(file) {
      if (!file || !file.type || !file.type.startsWith("image/")) return;
      if (state.feedbackScreenshots.length >= 4) {
        showToast("Máximo 4 capturas por reporte.", "info");
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        showToast("La imagen supera el máximo de 5 MB.", "err");
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === "string") {
          state.feedbackScreenshots.push({
            nombre: file.name || `captura_${Date.now()}.png`,
            data_url: reader.result,
          });
          renderFeedbackPreviews();
        }
      };
      reader.readAsDataURL(file);
    }

    async function loadFeedbackHistory() {
      const list = $("fb-history-list");
      if (!list) return;
      try {
        const data = await api("/api/feedback");
        const reps = data.reportes || [];
        list.innerHTML = reps.length
          ? reps
              .map((r) => {
                const badgeCls = r.tipo === "sugerencia" ? "badge-cyan" : "badge-amber";
                return `
                  <div class="fb-history-row">
                    <div>
                      <span class="badge ${badgeCls}">${esc(r.tipo)}</span>
                      <strong>${esc(r.titulo)}</strong>
                      <span class="meta-label"> · ${r.capturas_count || 0} captura(s)</span>
                    </div>
                    ${r.url_github_issue ? `<a class="btn-link" href="${esc(r.url_github_issue)}" target="_blank" rel="noopener">GitHub &rarr;</a>` : ""}
                  </div>
                `;
              })
              .join("")
          : `<div class="muted-text">Aún no hay reportes guardados.</div>`;
      } catch (err) {
        list.innerHTML = `<div class="muted-text">${esc(err.message)}</div>`;
      }
    }

    $("btn-open-feedback")?.addEventListener("click", async () => {
      $("feedback-modal")?.classList.remove("hidden");
      await loadFeedbackHistory();
    });

    $("btn-close-feedback")?.addEventListener("click", () => {
      $("feedback-modal")?.classList.add("hidden");
    });

    $("feedback-modal")?.addEventListener("click", (ev) => {
      if (ev.target === $("feedback-modal")) {
        $("feedback-modal")?.classList.add("hidden");
      }
    });

    $("fb-screenshots-input")?.addEventListener("change", (ev) => {
      const files = Array.from(ev.target?.files || []);
      files.forEach(addFeedbackImageFile);
      if (ev.target) ev.target.value = "";
    });

    $("feedback-modal")?.addEventListener("paste", (ev) => {
      const items = Array.from(ev.clipboardData?.items || []);
      for (const item of items) {
        if (item.type && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) addFeedbackImageFile(f);
        }
      }
    });

    $("form-feedback")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const btn = $("btn-submit-feedback");
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/feedback", {
          method: "POST",
          body: JSON.stringify({
            tipo: $("fb-type")?.value || "fallo",
            titulo: $("fb-title")?.value || "",
            descripcion: $("fb-desc")?.value || "",
            pasos_reproducir: $("fb-steps")?.value || "",
            capturas: state.feedbackScreenshots,
            incluir_contexto_tecnico: Boolean($("fb-include-ctx")?.checked),
          }),
        });
        const rep = res.reporte;
        const ghLink = $("fb-github-link");
        if (ghLink && rep.url_github_issue) {
          ghLink.href = rep.url_github_issue;
          ghLink.classList.remove("hidden");
        }
        const note = $("fb-result-note");
        if (note) {
          note.textContent = `Guardado en ${rep.ruta_carpeta} (${(rep.capturas || []).length} captura(s)).`;
          note.classList.remove("hidden");
        }
        $("form-feedback").reset();
        state.feedbackScreenshots = [];
        renderFeedbackPreviews();
        showToast("Reporte guardado correctamente", "ok");
        await loadFeedbackHistory();
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    $("btn-toggle-inspector")?.addEventListener("click", () => {
      $("inspector-panel")?.classList.toggle("hidden");
      $("btn-toggle-inspector").classList.toggle("active");
    });

    $("btn-refresh-hw")?.addEventListener("click", async () => {
      const btn = $("btn-refresh-hw");
      btn.disabled = true;
      try {
        const st = await api("/api/hardware/redetect", { method: "POST", body: "{}" });
        updateStatusUI(st);
        await Promise.all([loadBook(false), loadCatalog()]);
        showToast("Hardware redetectado correctamente", "ok");
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });

    $("locale-lang-select")?.addEventListener("change", async (ev) => {
      try {
        const cfg = await api("/api/settings/locale", {
          method: "POST",
          body: JSON.stringify({ idioma: ev.currentTarget.value }),
        });
        state.locale = cfg;
        if ($("locale-region-select")) $("locale-region-select").value = cfg.region_normativa;
        if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa;
        if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion;
        applyLocaleUI(cfg.idioma);
        await Promise.all([loadFineTuning(), loadCatalog()]);
        showToast(`Idioma actualizado: ${cfg.nombre_idioma}`, "ok");
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("locale-region-select")?.addEventListener("change", async (ev) => {
      try {
        const cfg = await api("/api/settings/locale", {
          method: "POST",
          body: JSON.stringify({ region_normativa: ev.currentTarget.value }),
        });
        state.locale = cfg;
        if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa;
        if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion;
        await loadCatalog();
        showToast(`Normativa actualizada: ${cfg.region_normativa}`, "ok");
      } catch (err) {
        showToast(err.message, "err");
      }
    });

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

    $("chk-show-incompatible-models")?.addEventListener("change", () => {
      renderPhase3Models();
    });
    $("phase3-domain-select")?.addEventListener("change", aplicarFiltroEspecialidadMSDA);
    ["chk-filter-tools", "chk-filter-vision", "chk-filter-ens", "chk-filter-eu-ai-act"].forEach((id) => {
      $(id)?.addEventListener("change", aplicarFiltroEspecialidadMSDA);
    });

    async function ejecutarBusquedaRemotaModelos() {
      const btn = $("btn-remote-search");
      const statusEl = $("remote-search-status");
      const resultsEl = $("remote-search-results");
      if (!resultsEl) return;
      if (btn) btn.disabled = true;
      if (statusEl) statusEl.textContent = "Buscando en repositorios externos...";
      try {
        const params = new URLSearchParams({
          q: $("remote-search-q")?.value || "",
          repo: $("remote-search-repo")?.value || "todos",
          cuant: $("remote-search-quant")?.value || "",
          tamano_max: $("remote-search-max-gb")?.value || "",
          tarea: $("remote-search-task")?.value || "todos",
          solo_compatibles: $("remote-search-compatible")?.checked ? "1" : "0",
        });
        const data = await api(`/api/models/search?${params.toString()}`);
        const lista = data.resultados || [];
        const ocultados = Number(data.ocultados_hardware || 0);
        if (statusEl) {
          statusEl.textContent = `${lista.length} modelo(s) encontrado(s)` +
            (ocultados > 0 ? ` · ${ocultados} ocultado(s) por no caber en tu hardware` : "");
        }
        resultsEl.innerHTML = lista.length
          ? lista.map((item, idx) => {
              const nivel = item.nivel_confianza || "comunidad";
              const confCls =
                nivel === "oficial"
                  ? "badge-emerald"
                  : nivel === "verificado"
                    ? "badge-cyan"
                    : nivel === "experimental"
                      ? "badge-amber"
                      : "badge-muted";
              const confTxt = `${item.etiqueta_confianza || "Comunidad"}${item.score_confianza != null ? ` · ${item.score_confianza}/100` : ""}`;
              const motivosTxt = Array.isArray(item.motivos_confianza) ? item.motivos_confianza.join(" | ") : "";
              const repoLow = String(item.repo_origen || "").toLowerCase();
              const localMatch = (state.models || []).find(
                (m) =>
                  m.id === item.id ||
                  (repoLow && String(m.repo_hf || "").toLowerCase() === repoLow)
              );
              const yaEnDisco = Boolean(localMatch?.en_disco);
              const yaDescartado = Boolean(!yaEnDisco && localMatch?.descartado);
              const estadoBadge = yaEnDisco
                ? `<span class="badge badge-emerald">En disco</span>`
                : yaDescartado
                  ? `<span class="badge badge-amber" title="${esc(localMatch.motivo_descarte || "Descartado previamente")}">Descartado</span>`
                  : "";
              const descartadoNote = yaDescartado
                ? `<div class="muted-text" style="font-size:11px;color:#b45309;margin-top:3px;">Ya probado y descartado${localMatch.motivo_descarte ? `: ${esc(localMatch.motivo_descarte)}` : ""}</div>`
                : "";
              const btnAddHtml = yaEnDisco
                ? `<button class="btn btn-outline btn-xs" type="button" disabled>Ya en disco &#10003;</button>`
                : `<button class="btn btn-primary btn-xs btn-add-remote-model" data-idx="${idx}" type="button">${yaDescartado ? "Descargar de nuevo" : "Añadir y descargar"}</button>`;
              return `
              <div class="dl-card">
                <div class="dl-card-head">
                  <div>
                    <strong>${esc(item.nombre_legible)}</strong>
                    <div class="muted-text">${esc(item.repositorio)} · ${esc(item.cuantizacion)} · ${Number(item.tamano_gb || 0).toFixed(2)} GB · ${esc(item.categoria)}</div>
                  </div>
                  <div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap;justify-content:flex-end;">
                    ${estadoBadge}
                    <span class="badge ${confCls}" title="${esc(motivosTxt)}">${esc(confTxt)}</span>
                    <span class="badge ${item.viable_hardware ? "badge-emerald" : "badge-amber"}">
                      ${item.viable_hardware ? "Compatible" : "Exigente"}
                    </span>
                  </div>
                </div>
                <div class="muted-text" style="font-size:11.5px;word-break:break-all;">${esc(item.repo_origen)}</div>
                ${motivosTxt ? `<div class="muted-text" style="font-size:11px;margin-top:3px;">${esc(motivosTxt)}</div>` : ""}
                ${descartadoNote}
                <div class="row-actions" style="margin-top:8px;justify-content:flex-end;gap:6px;">
                  ${item.url_web ? `<a class="btn btn-ghost btn-xs" href="${esc(item.url_web)}" target="_blank" rel="noopener">Ver ficha</a>` : ""}
                  ${btnAddHtml}
                </div>
              </div>
            `;
            }).join("")
          : `<div class="muted-text">No se encontraron modelos con esos filtros.</div>`;
        resultsEl.querySelectorAll(".btn-add-remote-model").forEach((b) => {
          b.addEventListener("click", async () => {
            const item = lista[Number(b.dataset.idx)];
            if (!item) return;
            b.disabled = true;
            try {
              const addRes = await api("/api/models/catalog/add", {
                method: "POST",
                body: JSON.stringify(item),
              });
              const modId = addRes?.modelo?.id || item.id;
              await api("/api/models/download", {
                method: "POST",
                body: JSON.stringify({ modelo_id: modId, async: true }),
              });
              showToast(`Descarga iniciada para '${modId}'`, "ok");
              startDownloadPolling();
              await loadCatalog();
            } catch (err) {
              showToast(err.message, "err");
              b.disabled = false;
            }
          });
        });
      } catch (err) {
        if (statusEl) statusEl.textContent = err.message || "Error al buscar modelos.";
        resultsEl.innerHTML = "";
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    }

  const osTuningModal = $("os-tuning-modal");
  const cerrarOsTuningModal = () => osTuningModal?.classList.add("hidden");
  $("btn-open-os-tuning-modal")?.addEventListener("click", () => {
    loadOsTuningStatus();
    osTuningModal?.classList.remove("hidden");
  });
  $("btn-close-os-tuning-modal")?.addEventListener("click", cerrarOsTuningModal);
  $("btn-cancel-os-tuning-modal")?.addEventListener("click", cerrarOsTuningModal);
  osTuningModal?.addEventListener("click", (ev) => {
    if (ev.target === osTuningModal) cerrarOsTuningModal();
  });

  $("btn-phase1-os-tuning-apply")?.addEventListener("click", async () => {
    const btn = $("btn-phase1-os-tuning-apply");
    const msg = $("phase1-os-tuning-msg");
    btn.disabled = true;
    try {
      const res = await api("/api/system/os-tuning/apply", { method: "POST", body: JSON.stringify({}) });
      if (msg) {
        msg.textContent = res.requiere_reinicio
          ? "Aplicado para todos los usuarios. Reinicia Windows para activar TdrDelay=30s."
          : "Aplicado.";
      }
      showToast("Optimización única aplicada", "ok");
      await loadOsTuningStatus();
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  $("btn-phase1-os-tuning-revert")?.addEventListener("click", async () => {
    const btn = $("btn-phase1-os-tuning-revert");
    const msg = $("phase1-os-tuning-msg");
    btn.disabled = true;
    try {
      await api("/api/system/os-tuning/revert", { method: "POST", body: JSON.stringify({}) });
      if (msg) msg.textContent = "Revertido. Reinicia Windows para restaurar TDR original.";
      showToast("Optimización revertida", "info");
      await loadOsTuningStatus();
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  $("btn-remote-search")?.addEventListener("click", ejecutarBusquedaRemotaModelos);
    $("remote-search-q")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        ejecutarBusquedaRemotaModelos();
      }
    });

    $("btn-pick-local-gguf")?.addEventListener("click", async () => {
      const btn = $("btn-pick-local-gguf");
      btn.disabled = true;
      try {
        const res = await api("/api/fs/pick", {
          method: "POST",
          body: JSON.stringify({ modo: "gguf" }),
        });
        if (res.cancelado) return;
        if (res.ruta && $("local-gguf-path")) $("local-gguf-path").value = res.ruta;
        if (res.nombre_sugerido && $("local-gguf-name") && !$("local-gguf-name").value.trim()) {
          $("local-gguf-name").value = res.nombre_sugerido;
        }
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });

    $("btn-import-local-gguf")?.addEventListener("click", async () => {
      const btn = $("btn-import-local-gguf");
      const ruta = ($("local-gguf-path")?.value || "").trim();
      const nombre_legible = ($("local-gguf-name")?.value || "").trim();
      const categoria = $("local-gguf-cat")?.value || "chat";
      const copiar = Boolean($("local-gguf-copy")?.checked);
      const statusEl = $("local-gguf-status");
      if (!ruta) {
        showToast("Selecciona o escribe la ruta del archivo .gguf.", "err");
        return;
      }
      btn.disabled = true;
      if (statusEl) statusEl.textContent = "Validando cabecera GGUF e importando modelo...";
      try {
        const res = await api("/api/models/import-local", {
          method: "POST",
          body: JSON.stringify({ ruta, nombre_legible, categoria, copiar }),
        });
        const mod = res.modelo || {};
        if (statusEl) {
          statusEl.textContent = `Importado '${mod.nombre_legible || mod.id}' (${Number(mod.tamano_gb || 0).toFixed(2)} GB). Ya disponible en Fase 4.`;
        }
        showToast(`Modelo '${mod.nombre_legible || mod.id}' importado correctamente.`, "ok");
        await Promise.all([loadCatalog(), refreshStatus()]);
      } catch (err) {
        if (statusEl) statusEl.textContent = `Error: ${err.message}`;
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });

    $("btn-download-selected-models")?.addEventListener("click", async () => {
      const btn = $("btn-download-selected-models");
      const pendingSel = getPendingSelectedModels();
      if (!pendingSel.length) {
        showToast("Todos tus modelos seleccionados ya están en disco.", "ok");
        return;
      }
      btn.disabled = true;
      showToast(`Descargando ${pendingSel.length} modelo(s) seleccionado(s)...`, "info");
      try {
        await api("/api/models/download-selected", {
          method: "POST",
          body: JSON.stringify({ modelos: pendingSel, async: true }),
        });
        startDownloadPolling();
      } catch (err) {
        showToast(err.message, "err");
        btn.disabled = false;
      }
    });

    $("btn-download-all-embeddings")?.addEventListener("click", async () => {
      const btn = $("btn-download-all-embeddings");
      btn.disabled = true;
      showToast("Descargando todos los embeddings conformes...", "info");
      try {
        await api("/api/models/download-compliant-embeddings", {
          method: "POST",
          body: JSON.stringify({ async: true }),
        });
        startDownloadPolling();
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });

    $("phase3-goal-group")?.querySelectorAll("[data-goal]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const obj = btn.getAttribute("data-goal");
        await api("/api/settings/fine-tuning", {
          method: "POST",
          body: JSON.stringify({ objetivo_uso: obj }),
        });
        await loadFineTuning();
        await loadRecommendations(obj);
      });
    });

    $("btn-calibrate-all-phase4")?.addEventListener("click", async () => {
      const btn = $("btn-calibrate-all-phase4");
      const locales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding");
      if (!locales.length) {
        showToast("No hay modelos descargados para probar.", "info");
        return;
      }
      btn.disabled = true;
      showToast(`Iniciando Auto (4 en 1) de ${locales.length} modelo(s) en disco (Barrido -> Tests -> CAM -> 16 Especialidades)...`, "info");
      try {
        setRightActivityVisible(true, false);
        const nivel = $("phase4-benchmark-level")?.value || "quick";
        const modoEval = $("phase4-eval-profile")?.value || "auto";
        for (const m of locales) {
          await api("/api/models/auto-calibrate", {
            method: "POST",
            body: JSON.stringify({
              modelo_id: m.id,
              perfil: "rapido",
              nivel,
              modo_evaluacion: modoEval,
              modo_cam: "rapido",
              async: true,
            }),
          });
        }
        startCalibrationPolling();
      } catch (err) {
        showToast(err.message, "err");
        btn.disabled = false;
      }
    });

    $("btn-calibrate-embeddings-phase4")?.addEventListener("click", async () => {
      const btn = $("btn-calibrate-embeddings-phase4");
      const embs = state.models.filter((m) => m.en_disco && m.categoria === "embedding");
      if (!embs.length) {
        showToast("No hay motores de embeddings descargados para probar.", "info");
        return;
      }
      btn.disabled = true;
      showToast(`Iniciando Auto 2-en-1 (Barrido -> Tests RAG) de ${embs.length} embedding(s)...`, "info");
      try {
        setRightActivityVisible(true, false);
        const nivel = $("phase4-benchmark-level")?.value || "quick";
        await api("/api/embeddings/calibrate", {
          method: "POST",
          body: JSON.stringify({ todos: true, async: true, auto: true, nivel }),
        });
        startCalibrationPolling();
      } catch (err) {
        showToast(err.message, "err");
        btn.disabled = false;
      }
    });

    $("btn-tune-all-main")?.addEventListener("click", async () => {
      showToast("Ajustando parámetros hardware...", "info");
      try {
        const res = await api("/api/models/tune", { method: "POST", body: "{}" });
        showToast(`${(res.afinados || []).length} modelo(s) ajustado(s)`, "ok");
        await Promise.all([loadCatalog(), refreshStatus()]);
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("ft-temp")?.addEventListener("input", (ev) => {
      $("ft-temp-label").textContent = Number(ev.target.value).toFixed(2);
    });
    $("form-fine-tuning")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const res = await api("/api/settings/fine-tuning", {
          method: "POST",
          body: JSON.stringify({
            temperatura: Number($("ft-temp").value),
            prompt_madre: $("ft-prompt-madre").value,
          }),
        });
        state.fineTuning = res;
        updateFineTuneWarningUI(res);
        showToast("Ajuste fino guardado", res.modificado_manual ? "info" : "ok");
      } catch (err) {
        showToast(err.message, "err");
      }
    });
    $("btn-reset-finetune")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/settings/fine-tuning", {
          method: "POST",
          body: JSON.stringify({ restaurar_defecto: true }),
        });
        state.fineTuning = res;
        await loadFineTuning();
        showToast("Valores calibrados restaurados", "ok");
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-go-tune-models")?.addEventListener("click", () => openPhase(2, false));

    $("pair-select")?.addEventListener("change", (ev) => {
      const sel = ev.currentTarget;
      sel.title = sel.selectedOptions[0]?.textContent || "";
      const opt = sel.selectedOptions[0];
      const emb = opt ? opt.getAttribute("data-emb") : null;
      startEngine(sel.value, emb);
    });

    async function toggleBunkerMode() {
      const topBtn = $("btn-bunker-toggle-top");
      const p7Btn = $("btn-bunker-toggle-phase7");
      const currentCerrado = state.status?.bunker?.cerrado !== false;
      const nextCerrado = !currentCerrado;
      if (topBtn) topBtn.disabled = true;
      if (p7Btn) p7Btn.disabled = true;
      try {
        const res = await api("/api/bunker/mode", {
          method: "POST",
          body: JSON.stringify({ cerrado: nextCerrado }),
        });
        if (state.status) {
          state.status.bunker = res;
          updateStatusUI(state.status);
        }
        showToast(
          res.cerrado
            ? "Búnker cerrado: aislamiento 100% offline restaurado."
            : "Búnker abierto: modo desarrollo y acceso de red habilitados.",
          res.cerrado ? "ok" : "info"
        );
        await Promise.all([refreshStatus(), refreshTunnelStatus(), loadBook(false), loadTools()]);
        if (!res.cerrado) {
          api("/api/updates")
            .then((upd) => {
              if (state.status) {
                state.status.actualizaciones = upd;
                renderUpdatesBanner(upd, false);
              }
            })
            .catch(() => {});
        }
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        if (topBtn) topBtn.disabled = false;
        if (p7Btn) p7Btn.disabled = false;
      }
    }

    $("btn-bunker-toggle-top")?.addEventListener("click", toggleBunkerMode);
    $("btn-bunker-toggle-phase7")?.addEventListener("click", toggleBunkerMode);

    $("btn-idle-shutdown-toggle")?.addEventListener("click", async () => {
      const btn = $("btn-idle-shutdown-toggle");
      const current = state.status?.cierre_inactividad_activo !== false;
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/system/idle-shutdown", {
          method: "POST",
          body: JSON.stringify({ activo: !current }),
        });
        showToast(
          res.cierre_inactividad_activo
            ? "Cierre automático por inactividad activado (30 min)."
            : "Cierre automático por inactividad desactivado (permanece abierto).",
          "info"
        );
        await refreshStatus();
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    async function askPhaseCopilot() {
      const inp = $("phase-copilot-input");
      const replyEl = $("phase-copilot-reply");
      const actionsEl = $("phase-copilot-actions");
      const q = inp?.value?.trim() || "";
      if (!q || !replyEl || !actionsEl) return;
      replyEl.textContent = "Consultando asistente...";
      actionsEl.innerHTML = "";
      try {
        const res = await api("/api/asistente_fases", {
          method: "POST",
          body: JSON.stringify({ consulta: q }),
        });
        replyEl.textContent = res.respuesta || "";
        (res.acciones_propuestas || []).forEach((acc) => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "btn btn-outline btn-xs";
          b.textContent = `Confirmar: ${acc.titulo}`;
          b.addEventListener("click", async () => {
            b.disabled = true;
            try {
              await api(acc.endpoint, {
                method: acc.metodo || "POST",
                body: JSON.stringify(acc.payload || {}),
              });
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

    $("btn-phase-copilot-ask")?.addEventListener("click", askPhaseCopilot);
    document.querySelectorAll("[data-copilot-q]").forEach((chip) => {
      chip.addEventListener("click", () => {
        const inp = $("phase-copilot-input");
        if (inp) {
          inp.value = chip.getAttribute("data-copilot-q") || "";
          askPhaseCopilot();
        }
      });
    });
    $("phase-copilot-input")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        askPhaseCopilot();
      }
    });

    $("btn-privacy-toggle")?.addEventListener("click", async () => {
      const current = $("privacy-mode-label").textContent.trim();
      const nextMode = current === "rgpd_estricto" ? "estandar" : "rgpd_estricto";
      try {
        await api("/api/privacy", { method: "POST", body: JSON.stringify({ modo: nextMode }) });
        showToast(`Privacidad cambiada a '${nextMode}'`, "ok");
        await Promise.all([refreshStatus(), loadBook(false)]);
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-pick-folder")?.addEventListener("click", () => pickNativePath("folder"));
    $("btn-pick-files")?.addEventListener("click", () => pickNativePath("files"));
    $("btn-toggle-new-project")?.addEventListener("click", () => {
      $("form-new-project").classList.toggle("hidden");
    });
    $("btn-cancel-new-project")?.addEventListener("click", () => {
      $("form-new-project").classList.add("hidden");
    });

    $("form-new-project")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const res = await api("/api/projects", {
          method: "POST",
          body: JSON.stringify({
            nombre: $("proj-name").value,
            ruta_directorio: $("proj-path").value,
            descripcion: $("proj-desc").value,
          }),
        });
        $("form-new-project").reset();
        $("form-new-project").classList.add("hidden");
        showToast(`Proyecto '${res.proyecto.nombre}' indexado`, "ok");
        await loadProjects();
        await selectProject(res.proyecto.id);
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("rag-mode-select")?.addEventListener("change", (ev) => {
      const val = ev.target?.value;
      if (val === "exclusivo" || val === "complementario" || val === "general") {
        state.ragMode = val;
        try {
          localStorage.setItem("guarida_rag_mode", val);
        } catch (_) {}
        updateRagSelectionStatus();
      }
    });

    $("btn-toggle-all-files")?.addEventListener("click", () => {
      if (!state.activeProjectId) return;
      const allFiles = state.projectFilesByProject[state.activeProjectId] || [];
      if (!allFiles.length) return;
      const selectedCount = getSelectedFilesForProject(state.activeProjectId).length;
      const excl = selectedCount > 0 ? new Set(allFiles) : new Set();
      saveExcludedFilesSet(state.activeProjectId, excl);
      $("project-files-list")?.querySelectorAll(".file-selector-cb").forEach((cb) => {
        const shouldCheck = selectedCount === 0;
        cb.checked = shouldCheck;
        cb.closest(".file-row")?.classList.toggle("is-unselected", !shouldCheck);
      });
      updateRagSelectionStatus();
    });

    $("btn-reindex-active")?.addEventListener("click", async () => {
      if (!state.activeProjectId) return;
      showToast("Reindexando proyecto...", "info");
      try {
        const res = await api("/api/projects/index", {
          method: "POST",
          body: JSON.stringify({ proyecto_id: state.activeProjectId }),
        });
        const r = res.resumen || {};
        showToast(`Indexados ${r.archivos_procesados ?? 0} archivos, ${r.nodos_ast ?? 0} nodos AST`, "ok");
        await loadProjects();
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-new-session")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/sessions", {
          method: "POST",
          body: JSON.stringify({
            proyecto_id: state.activeProjectId,
            modelo_id: $("pair-select")?.value || null,
          }),
        });
        await openSession(res.sesion.id);
        await loadSessions();
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("chk-show-superseded")?.addEventListener("change", loadMemory);
    $("form-new-fact")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await api("/api/memory", {
          method: "POST",
          body: JSON.stringify({
            sujeto: $("fact-subject").value,
            predicado: $("fact-predicate").value,
            objeto: $("fact-object").value,
            proyecto_id: state.activeProjectId,
            sesion_id: state.activeSessionId,
          }),
        });
        $("form-new-fact").reset();
        showToast("Hecho guardado en memoria declarativa", "ok");
        await loadMemory();
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-expand-ast")?.addEventListener("click", () => {
      if (state.activeProjectId) {
        loadProjectFilesAndAst(state.activeProjectId, $("ast-seed-input").value.trim());
      } else {
        showToast("Indexa o selecciona primero un proyecto en Fase 4.", "info");
      }
    });
    $("btn-clear-ast-seed")?.addEventListener("click", () => {
      if ($("ast-seed-input")) $("ast-seed-input").value = "";
      if (state.activeProjectId) {
        loadProjectFilesAndAst(state.activeProjectId, "");
      }
    });
    $("ast-project-select")?.addEventListener("change", (ev) => {
      const pid = ev.currentTarget.value;
      if (pid) selectProject(pid);
    });

    $("downloads-model-filters")?.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("downloads-model-filters").querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.downloadsModelFilter = btn.getAttribute("data-filter");
        renderPhase3Models();
      });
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
          if (!pendientes.length) {
            showToast("Todas las herramientas están al día.", "info");
            await Promise.all([refreshStatus(), loadTools()]);
            return;
          }
          showToast(`Se detectaron ${pendientes.length} actualización(es). Pulsa Actualizar (${pendientes.length}) para instalarlas.`, "ok");
          await Promise.all([refreshStatus(), loadTools()]);
          return;
        }

        if (btn) btn.textContent = "Actualizando...";
        startDownloadPolling();
        const llamaUpd = pendientes.find((u) => u.herramienta === "llama-server");
        const otrasUpd = pendientes.filter((u) => u.herramienta !== "llama-server");
        if (llamaUpd) {
          showToast(`Actualizando llama-server a ${llamaUpd.version_remota || "nueva versión"}...`, "info");
          const res = await api("/api/updates/apply", { method: "POST", body: JSON.stringify({}) });
          showToast(
            res.promovida ? `llama-server actualizado a ${res.version_nueva}` : `Rollback en llama-server: ${res.motivo_rollback}`,
            res.promovida ? "ok" : "err"
          );
        }
        for (const u of otrasUpd) {
          showToast(`Actualizando '${u.herramienta}'...`, "info");
          await api("/api/tools/download", {
            method: "POST",
            body: JSON.stringify({ herramienta_id: u.herramienta, forzar: true }),
          });
        }
        const updDespues = await api("/api/updates?comprobar=1");
        if (state.status) state.status.actualizaciones = updDespues;
        await Promise.all([refreshStatus(), loadTools(), loadBook(false)]);
        showToast("Actualización de herramientas completada.", "ok");
      } catch (err) {
        showToast(err.message || "Error al actualizar herramientas", "err");
      } finally {
        if (btn) btn.disabled = false;
        renderPhase3Tools();
      }
    });
    $("btn-download-all-tools")?.addEventListener("click", async () => {
      const btn = $("btn-download-all-tools");
      btn.disabled = true;
      showToast("Descargando herramientas faltantes...", "info");
      startDownloadPolling();
      try {
        const res = await api("/api/tools/download", {
          method: "POST",
          body: JSON.stringify({ herramienta_id: "all" }),
        });
        state.tools = res.herramientas || [];
        renderPhase3Tools();
        await loadBook(false);
        showToast("Herramientas actualizadas", "ok");
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });

    document.querySelectorAll(".chip-btn[data-prompt], .starter-card[data-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => sendChatMessage(btn.getAttribute("data-prompt")));
    });
    document.querySelectorAll(".cmd-chip[data-insert]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = $("chat-input");
        input.value = btn.getAttribute("data-insert");
        input.focus();
      });
    });

    $("btn-stop-chat")?.addEventListener("click", stopCurrentChat);

    function syncWebAuthUI() {
      const chkWeb = $("chk-web-search");
      const webPill = $("btn-web-auth-pill");
      const activoWeb = Boolean(chkWeb?.checked);
      if (webPill) {
        webPill.textContent = activoWeb ? "🌐 Web: ON" : "🌐 Web: OFF";
        webPill.classList.toggle("pill-active", activoWeb);
      }
    }
    $("chk-web-search")?.addEventListener("change", syncWebAuthUI);
    $("btn-web-auth-pill")?.addEventListener("click", () => {
      const chkWeb = $("chk-web-search");
      if (!chkWeb || chkWeb.disabled) return;
      chkWeb.checked = !chkWeb.checked;
      syncWebAuthUI();
    });

    $("chat-form")?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const input = $("chat-input");
      const val = input.value;
      if (!val.trim()) return;
      input.value = "";
      sendChatMessage(val);
    });
    $("chat-input")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        $("chat-form").requestSubmit();
      }
    });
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

  function renderTunnelInfo(st) {
    const box = $("tunnel-info-box");
    const urlEl = $("tunnel-url-text");
    const tokEl = $("tunnel-token-text");
    if (!box) return;
    if (st && st.activo && st.url_publica) {
      if (urlEl) urlEl.textContent = st.url_publica;
      if (tokEl) tokEl.textContent = st.token_acceso || "--";
      box.classList.remove("hidden");
    } else {
      box.classList.add("hidden");
    }
  }

  async function refreshMultiAgentStatus() {
    const badge = $("agent-orchestrator-badge");
    if (!badge) return;
    try {
      const st = await api("/api/agents/status");
      badge.textContent = st.git_disponible ? "Git Worktree Listo" : "Modo Sandbox Aislado";
    } catch (_) {}
  }

  async function runMultiAgentCycle() {
    const btn = $("btn-run-multiagent");
    const out = $("agent-orchestrator-result");
    const tarea = ($("agent-task-input")?.value || "").trim();
    if (!tarea) {
      showToast("Describe primero una tarea para el Orquestador Multi-Agente.", "info");
      return;
    }
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/agents/run", {
        method: "POST",
        body: JSON.stringify({
          tarea,
          proyecto_id: state.activeProjectId || null,
        }),
      });
      if (out) {
        out.innerHTML = `<strong>${esc(res.estado)}</strong> (${res.iteraciones} iter.) · Archivos: <code>${esc((res.archivos_modificados || []).join(", ") || "ninguno")}</code><br/><span>${esc(res.motivo_final || "")}</span>`;
      }
      showToast(`Orquestador: ${res.estado}`, res.exito ? "ok" : "err");
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function refreshCoordinadorStatus() {
    const badge = $("coord-cpu-badge");
    const info = $("coord-cpu-info");
    if (!badge) return;
    try {
      const st = await api("/api/coordinador/status");
      badge.textContent = st.disponible
        ? `${st.modelo_coordinador_id || "llm.asm"} · CPU`
        : "Sin modelo sub-1B en disco";
      if (info) {
        info.innerHTML = `Backend: <code>${esc(st.backend)}</code> · Puerto CPU: <code>${st.puerto_cpu}</code> · VRAM libre especialista: <strong>${st.vram_especialista_libre_pct}%</strong>`;
      }
    } catch (_) {}
  }

  async function probarEnrutamientoCoordinador() {
    const inp = $("coord-test-input");
    const out = $("coord-test-result");
    const consulta = (inp?.value || "").trim();
    if (!consulta) {
      showToast("Escribe una consulta de prueba para enrutar.", "info");
      return;
    }
    try {
      const res = await api("/api/coordinador/route", {
        method: "POST",
        body: JSON.stringify({
          consulta,
          proyecto_id: state.activeProjectId || null,
        }),
      });
      const d = res.decision || {};
      if (out) {
        out.innerHTML = `Destino: <strong>${esc(d.destino)}</strong> (${esc(d.rol_objetivo)}) · GPU: <strong>${d.requiere_gpu ? "Sí" : "No (CPU puro)"}</strong> — ${esc(d.motivo)}`;
      }
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  async function refreshOpenCodeStatus() {
    const badge = $("opencode-status-badge");
    const box = $("opencode-result-box");
    if (!badge) return;
    try {
      const qs = state.activeProjectId
        ? `?proyecto_id=${encodeURIComponent(state.activeProjectId)}`
        : "";
      const st = await api(`/api/opencode/status${qs}`);
      badge.textContent = st.instalado
        ? `Detectado (${st.version || st.esquema_detectado})`
        : `Listo para generar (${st.esquema_detectado})`;
      if (box) {
        const modeloTxt = st.modelo_guarida_activo ? `guarida/${st.modelo_guarida_activo}` : "ningún modelo generativo descargado";
        const actualTxt = st.modelo_actual_config ? ` · Configurado ahora: ${st.modelo_actual_config}` : "";
        box.innerHTML = `Endpoint: <code>${esc(st.base_url || "")}</code> · Modelo objetivo: <code>${esc(modeloTxt)}</code>${esc(actualTxt)}`;
      }
    } catch (_) {}
  }

  async function syncOpenCode() {
    const btn = $("btn-sync-opencode");
    const box = $("opencode-result-box");
    const destino = $("opencode-target")?.value || "global";
    const schemaSel = $("opencode-schema")?.value || "auto";
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/opencode/sync", {
        method: "POST",
        body: JSON.stringify({
          destino,
          proyecto_id: state.activeProjectId || null,
          modelo_id: $("pair-select")?.value || null,
          version_esquema: schemaSel === "auto" ? null : schemaSel,
        }),
      });
      showToast(`OpenCode sincronizado -> ${res.modelo_opencode}`, "ok");
      if (box) {
        box.innerHTML = `<strong>Sincronizado (${esc(res.esquema)}):</strong> <code>${esc(res.modelo_opencode)}</code> en <code>${esc(res.ruta_config)}</code>`;
      }
      await refreshOpenCodeStatus();
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function refreshTunnelStatus() {
    const btn = $("btn-tunnel-toggle");
    const lbl = $("tunnel-status-label");
    if (!btn || !lbl) return;
    try {
      const st = await api("/api/tunnel/status");
      lbl.textContent = st.activo ? "ON" : "OFF";
      btn.title = st.activo ? `Túnel activo: ${st.url_publica}` : "Abrir o cerrar túnel HTTPS (cloudflared)";
      renderTunnelInfo(st);
    } catch (_) {}
  }

  async function toggleTunnel() {
    const btn = $("btn-tunnel-toggle");
    const lbl = $("tunnel-status-label");
    btn.disabled = true;
    try {
      const st = await api("/api/tunnel/status");
      if (st.activo) {
        await api("/api/tunnel/stop", { method: "POST", body: "{}" });
        lbl.textContent = "OFF";
        renderTunnelInfo({ activo: false });
        showToast("Acceso remoto cerrado.", "info");
      } else {
        showToast("Abriendo túnel HTTPS cifrado...", "info");
        const info = await api("/api/tunnel/start", { method: "POST", body: "{}" });
        lbl.textContent = "ON";
        renderTunnelInfo({ activo: true, url_publica: info.url_publica, token_acceso: info.token_acceso });
        showToast("Túnel HTTPS abierto.", "ok");
      }
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  }

  function renderOsPermissionsBar(items) {
    const bar = $("os-permissions-bar");
    if (!bar) return;
    const pendientes = (Array.isArray(items) ? items : []).filter((s) => s && s.estado === "pendiente");
    if (!pendientes.length) {
      bar.innerHTML = "";
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    bar.innerHTML = "";
    pendientes.forEach((sol) => {
      const card = document.createElement("div");
      card.className = `os-perm-card${sol.elevado ? " is-elevated" : ""}`;

      const hdr = document.createElement("div");
      hdr.className = "os-perm-header";
      const title = document.createElement("strong");
      title.textContent = `Permiso de SO solicitado (${sol.accion})`;
      hdr.appendChild(title);
      if (sol.elevado) {
        const badge = document.createElement("span");
        badge.className = "os-perm-badge";
        badge.textContent = "Privilegios elevados · Requiere autorizacion del SO";
        hdr.appendChild(badge);
      }
      card.appendChild(hdr);

      const cmdEl = document.createElement("code");
      cmdEl.className = "os-perm-cmd";
      cmdEl.textContent = sol.objetivo || "";
      card.appendChild(cmdEl);

      if (sol.motivo) {
        const mot = document.createElement("div");
        mot.className = "muted";
        mot.textContent = `Motivo: ${sol.motivo}`;
        card.appendChild(mot);
      }

      const actions = document.createElement("div");
      actions.className = "os-perm-actions";

      const btnApprove = document.createElement("button");
      btnApprove.type = "button";
      btnApprove.className = "btn btn-primary btn-xs";
      btnApprove.textContent = sol.elevado ? "Aprobar y solicitar al SO" : "Aprobar y ejecutar";
      btnApprove.addEventListener("click", async () => {
        btnApprove.disabled = true;
        try {
          const resp = await api("/api/os/permissions/approve", {
            method: "POST",
            body: JSON.stringify({ solicitud_id: sol.solicitud_id, aprobado: true }),
          });
          const resSol = resp.solicitud || {};
          if (resSol.estado === "ejecutada") {
            const outTxt = resSol.stdout ? `\n${resSol.stdout}` : "";
            showToast(`Accion ejecutada (${resSol.detalle_resultado || "OK"})`, "success");
            appendChatMessage("assistant", `**Permiso SO aprobado [${sol.solicitud_id}]**: ${resSol.detalle_resultado || "Ejecutado"}${outTxt}`, [], null);
          } else {
            showToast(`Solicitud ${resSol.estado}: ${resSol.detalle_resultado || "Denegada"}`, "warning");
          }
        } catch (err) {
          showToast(err.message || "Error al aprobar permiso SO.", "error");
        } finally {
          await refreshOsPermissions();
        }
      });

      const btnDeny = document.createElement("button");
      btnDeny.type = "button";
      btnDeny.className = "btn btn-ghost btn-xs";
      btnDeny.textContent = "Denegar";
      btnDeny.addEventListener("click", async () => {
        btnDeny.disabled = true;
        try {
          await api("/api/os/permissions/approve", {
            method: "POST",
            body: JSON.stringify({ solicitud_id: sol.solicitud_id, aprobado: false }),
          });
          showToast("Solicitud de SO denegada.", "info");
        } catch (err) {
          showToast(err.message || "Error al denegar permiso SO.", "error");
        } finally {
          await refreshOsPermissions();
        }
      });

      actions.appendChild(btnApprove);
      actions.appendChild(btnDeny);
      card.appendChild(actions);
      bar.appendChild(card);
    });
  }

  async function refreshOsPermissions() {
    try {
      const data = await api("/api/os/permissions?pendientes=1");
      renderOsPermissionsBar(data.solicitudes || []);
    } catch {
      /* ignorar si aun no autenticado */
    }
  }

  async function escanearTemporalesUI() {
    const el = $("phase6-temp-summary");
    if (!el) return;
    const incluirLogs = Boolean($("chk-temp-incluir-logs")?.checked);
    el.textContent = "Escaneando temporales seguros...";
    try {
      const res = await api(`/api/system/temp-cleanup?incluir_logs=${incluirLogs ? "1" : "0"}`);
      const items = (res.elementos || []).slice(0, 6).map((x) => `${x.relativa} (${x.edad_horas}h)`).join(", ");
      el.textContent = res.total_archivos > 0
        ? `Encontrados ${res.total_archivos} archivo(s) recuperables (${res.mb_recuperables} MB): ${items}${res.total_archivos > 6 ? "..." : ""}`
        : "No hay archivos temporales pendientes de limpieza.";
    } catch (err) {
      el.textContent = `Error al escanear temporales: ${err.message}`;
    }
  }

  async function limpiarTemporalesUI() {
    const el = $("phase6-temp-summary");
    const incluirLogs = Boolean($("chk-temp-incluir-logs")?.checked);
    try {
      const res = await api("/api/system/temp-cleanup", {
        method: "POST",
        body: JSON.stringify({ incluir_logs: incluirLogs, dry_run: false }),
      });
      if (el) {
        el.textContent = `Limpieza completada: ${res.eliminados} archivo(s) eliminados (${res.mb_liberados} MB liberados).`;
      }
      showToast(`Temporales limpiados (${res.mb_liberados} MB liberados).`, "ok");
    } catch (err) {
      if (el) el.textContent = `Error en limpieza: ${err.message}`;
      showToast(err.message, "error");
    }
  }

  async function cargarEstadoWorkerUI() {
    const badge = $("worker-health-badge");
    const summary = $("worker-status-summary");
    const listEl = $("worker-tasks-list");
    if (!badge || !summary) return;
    try {
      const [health, metrics, tasks] = await Promise.all([
        api("/api/worker/health"),
        api("/api/worker/metrics"),
        api("/api/worker/tasks?limit=5"),
      ]);
      badge.textContent = health.ok ? "Worker Activo" : "Worker Degradado";
      badge.className = `badge ${health.ok ? "badge-emerald" : "badge-rose"}`;
      const m = metrics.metricas || metrics;
      summary.textContent = `Tareas completadas: ${m.completadas ?? 0} · Ahorro estimado: ${m.ahorro_tokens_estimado ?? 0} tok · Caché hits: ${m.cache_hits ?? 0}`;
      if (listEl) {
        const items = tasks.tareas || [];
        listEl.innerHTML = items.length
          ? items.map((t) => `<div>• <code>${escapeHtml(t.capability || t.tipo || "")}</code> — ${escapeHtml(t.estado || "")}</div>`).join("")
          : "Sin tareas recientes en la cola del Worker.";
      }
    } catch (err) {
      badge.textContent = "Worker No Disponible";
      badge.className = "badge badge-rose";
      summary.textContent = err.message;
    }
  }

  async function encolarTareaWorkerUI() {
    const cap = $("worker-capability-select")?.value || "check_git_changes";
    const raw = ($("worker-task-input")?.value || "").trim();
    let payload = {};
    if (raw.startsWith("{")) {
      try {
        payload = JSON.parse(raw);
      } catch (_e) {
        payload = { texto: raw };
      }
    } else if (raw) {
      payload = { texto: raw, ruta: raw };
    }
    try {
      const res = await api("/api/worker/tasks", {
        method: "POST",
        body: JSON.stringify({ capability: cap, payload, priority: 2 }),
      });
      showToast(`Tarea ${res.task_id || cap} encolada en Local Worker.`, "ok");
      await cargarEstadoWorkerUI();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function cargarEstadoOAuthUI() {
    const badge = $("oauth-status-badge");
    const summary = $("oauth-status-summary");
    if (!badge || !summary) return;
    try {
      const res = await api("/api/oauth/status");
      const provs = res.proveedores || {};
      const conectados = Object.entries(provs).filter(([, v]) => v.conectado).map(([k]) => k);
      badge.textContent = conectados.length ? `Conectado (${conectados.join(", ")})` : "Sin cuentas conectadas";
      badge.className = `badge ${conectados.length ? "badge-emerald" : "badge-indigo"}`;
      summary.textContent = Object.entries(provs)
        .map(([k, v]) => `${k}: ${v.conectado ? (v.expirado ? "expirado" : "activo") : "desconectado"}`)
        .join(" · ");
    } catch (err) {
      badge.textContent = "Error OAuth";
      summary.textContent = err.message;
    }
  }

  async function iniciarOAuthUI() {
    const prov = $("oauth-provider-select")?.value || "google";
    const clientId = ($("oauth-client-id-input")?.value || "").trim();
    if (!clientId) {
      showToast("Introduce el Client ID OAuth2 antes de conectar.", "error");
      return;
    }
    try {
      const redirectUri = `${window.location.origin}/api/oauth/callback`;
      const res = await api("/api/oauth/start", {
        method: "POST",
        body: JSON.stringify({ proveedor: prov, client_id: clientId, redirect_uri: redirectUri }),
      });
      if (res.auth_url) {
        window.open(res.auth_url, "_blank", "noopener");
        showToast("Ventana OAuth2 abierta. Completa el inicio de sesión.", "ok");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function refrescarOAuthUI() {
    const prov = $("oauth-provider-select")?.value || "google";
    try {
      await api("/api/oauth/refresh", { method: "POST", body: JSON.stringify({ proveedor: prov }) });
      showToast(`Token de ${prov} refrescado.`, "ok");
      await cargarEstadoOAuthUI();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function cargarLineasRojasUI() {
    const listEl = $("phase7-red-lines-list");
    const kwEl = $("red-lines-keywords-input");
    if (!listEl) return;
    try {
      const res = await api("/api/security/red-lines");
      const cat = res.catalogo || [];
      listEl.innerHTML = cat.map((item) => `
        <label class="mini-card" style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;padding:8px;">
          <input type="checkbox" class="chk-red-line" value="${escapeHtml(item.id)}" ${item.activa ? "checked" : ""} />
          <div>
            <strong>${escapeHtml(item.titulo)}</strong>
            <div class="muted-text" style="font-size:11.5px;">${escapeHtml(item.descripcion)}</div>
          </div>
        </label>
      `).join("");
      if (kwEl) kwEl.value = (res.palabras_prohibidas || []).join(", ");
    } catch (_err) {
      listEl.textContent = "No se pudieron cargar las Líneas Rojas.";
    }
  }

  async function guardarLineasRojasUI() {
    const activas = Array.from(document.querySelectorAll(".chk-red-line:checked")).map((el) => el.value);
    const kwRaw = $("red-lines-keywords-input")?.value || "";
    const palabras_prohibidas = kwRaw.split(",").map((s) => s.trim()).filter(Boolean);
    try {
      await api("/api/security/red-lines", {
        method: "POST",
        body: JSON.stringify({ activas, palabras_prohibidas, actor: "usuario" }),
      });
      showToast("Líneas Rojas guardadas y activas.", "ok");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function init() {
    applyTheme(state.theme);
    wireActions();
    $("btn-scan-temporales")?.addEventListener("click", escanearTemporalesUI);
    $("btn-clean-temporales")?.addEventListener("click", limpiarTemporalesUI);
    $("btn-worker-refresh")?.addEventListener("click", cargarEstadoWorkerUI);
    $("btn-worker-enqueue")?.addEventListener("click", encolarTareaWorkerUI);
    $("btn-oauth-connect")?.addEventListener("click", iniciarOAuthUI);
    $("btn-oauth-refresh")?.addEventListener("click", refrescarOAuthUI);
    $("btn-save-red-lines")?.addEventListener("click", guardarLineasRojasUI);
    cargarEstadoWorkerUI();
    cargarEstadoOAuthUI();
    cargarLineasRojasUI();
    api("/api/calibration/progress")
      .then((calData) => {
        renderCalibrationBanner(calData);
        if (calData?.activa) startCalibrationPolling();
      })
      .catch(() => {});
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

    function syncPathsUI(p) {
      if (!p) return;
      if ($("path-datos-dir")) $("path-datos-dir").value = p.datos_dir || "";
      if ($("path-modelos-dir")) $("path-modelos-dir").value = p.modelos_dir || "";
      if ($("path-embeddings-dir")) {
        $("path-embeddings-dir").value = p.embeddings_separado ? (p.embeddings_dir || "") : "";
      }
      if ($("path-binarios-dir")) $("path-binarios-dir").value = p.binarios_dir || "";
      if ($("storage-modelos-dir-label")) $("storage-modelos-dir-label").textContent = p.modelos_dir || "--";
      if ($("storage-embeddings-dir-label")) $("storage-embeddings-dir-label").textContent = p.embeddings_dir || p.modelos_dir || "--";
      if ($("storage-embeddings-badge")) {
        const sep = Boolean(p.embeddings_separado);
        $("storage-embeddings-badge").textContent = sep ? "Embeddings en carpeta separada" : "Carpeta compartida";
        $("storage-embeddings-badge").className = sep ? "badge badge-cyan" : "badge badge-muted";
      }
    }

    async function loadCustomPaths() {
      try {
        const p = await api("/api/paths");
        syncPathsUI(p);
      } catch (_) {}
    }

    async function pickCustomPathFor(inputId) {
      try {
        const res = await api("/api/fs/pick", {
          method: "POST",
          body: JSON.stringify({ modo: "folder" }),
        });
        if (!res.cancelado && res.ok && res.ruta && $(inputId)) {
          $(inputId).value = res.ruta;
        }
      } catch (err) {
        showToast(err.message, "err");
      }
    }

    $("btn-pick-datos-dir")?.addEventListener("click", () => pickCustomPathFor("path-datos-dir"));
    $("btn-pick-modelos-dir")?.addEventListener("click", () => pickCustomPathFor("path-modelos-dir"));
    $("btn-pick-embeddings-dir")?.addEventListener("click", () => pickCustomPathFor("path-embeddings-dir"));
    $("btn-pick-binarios-dir")?.addEventListener("click", () => pickCustomPathFor("path-binarios-dir"));
    $("btn-pick-storage-dest")?.addEventListener("click", () => pickCustomPathFor("storage-destino-dir"));

    $("btn-apply-storage-move")?.addEventListener("click", async () => {
      const alcance = $("storage-move-scope")?.value || "todos";
      const destino = $("storage-destino-dir")?.value?.trim() || "";
      const moverArchivos = Boolean($("storage-move-files-chk")?.checked);
      const box = $("storage-move-result");
      const btn = $("btn-apply-storage-move");
      if (!destino) {
        showToast("Selecciona o escribe una carpeta destino.", "err");
        return;
      }
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/models/move-storage", {
          method: "POST",
          body: JSON.stringify({
            alcance,
            destino_dir: destino,
            mover_archivos: moverArchivos,
          }),
        });
        syncPathsUI(res.rutas);
        const nMov = (res.movidos || []).length;
        const nDb = res.cascada?.db_modelos_actualizados ?? 0;
        const nErr = (res.errores || []).length;
        const nOmit = (res.omitidos || []).length;
        const libre = res.espacio_libre_destino_gb != null ? `${res.espacio_libre_destino_gb} GB libres` : "";
        const msg = `Listo (${res.alcance}): ${nMov} movido(s), ${nDb} ruta(s) actualizada(s) en SQLite, ${nOmit} omitido(s), ${nErr} error(es). ${libre}`.trim();
        if (box) {
          box.classList.remove("hidden");
          box.textContent = msg + (nErr ? " Revisa los conflictos en los registros." : "");
        }
        showToast(msg, nErr ? "info" : "ok");
        if (typeof loadCatalog === "function") await loadCatalog();
      } catch (err) {
        if (box) {
          box.classList.remove("hidden");
          box.textContent = `Error: ${err.message}`;
        }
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
        showToast(
          res.requiere_reinicio
            ? "Rutas guardadas en rutas.json. Reinicia GuarIdA para aplicar datos/binarios."
            : "Rutas de modelos y embeddings actualizadas.",
          "ok"
        );
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    $("btn-reset-paths")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/paths", {
          method: "POST",
          body: JSON.stringify({ restaurar_defecto: true }),
        });
        syncPathsUI(res);
        showToast("Rutas restauradas a los valores predeterminados. Reinicia GuarIdA.", "info");
      } catch (err) {
        showToast(err.message, "err");
      }
    });

    loadCustomPaths();
    window.addEventListener("pagehide", (ev) => {
      if (!ev.persisted) enviarBeaconCierre("tab_closed");
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) refreshStatus();
    });

    const tareasIniciales = [
      ["estado", refreshStatus],
      ["permisos_so", refreshOsPermissions],
      ["idioma", loadLocaleConfig],
      ["ajuste_fino", loadFineTuning],
      ["fases", () => loadBook(true)],
      ["tunel", refreshTunnelStatus],
      ["proyectos", loadProjects],
      ["sesiones", loadSessions],
      ["memoria", loadMemory],
      ["catalogo", loadCatalog],
      ["herramientas", loadTools],
    ];
    const resultadosInit = await Promise.allSettled(tareasIniciales.map(([, fn]) => fn()));
    resultadosInit.forEach((res, idx) => {
      if (res.status === "rejected") {
        console.warn(`[GuarIdA] Fallo inicial en '${tareasIniciales[idx][0]}':`, res.reason);
      }
    });
    const fallosCriticos = resultadosInit.filter(
      (res, idx) => res.status === "rejected" && ["estado", "fases", "catalogo"].includes(tareasIniciales[idx][0])
    );
    if (fallosCriticos.length) {
      showToast("Algunos paneles iniciales no pudieron cargarse. Revisa el registro local.", "err");
    }
    const mant = state.status?.mantenimiento;
    if (mant) {
      const nLim = (mant.eliminados || []).length + (mant.part_eliminados || []).length;
      if (nLim > 0) {
        const mb = Number(mant.mb_liberados_total || 0);
        const espTxt = mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${mb.toFixed(0)} MB`;
        showToast(
          `Mantenimiento automático: se limpiaron ${nLim} archivo(s) dañado(s)/incompleto(s) (${espTxt} liberados). Puedes volver a descargarlos en Fase 1.`,
          "info"
        );
      }
    }
    try {
      const prog = await api("/api/downloads/progress");
      if (prog.activas) startDownloadPolling();
    } catch (_) {}
    try {
      const calProg = await api("/api/calibration/progress");
      if (calProg.activa) startCalibrationPolling();
    } catch (_) {}
    setInterval(refreshStatus, 3000);

    const btnComPrev = $("btn-community-preview");
    const btnComConf = $("btn-community-confirm");
    if (btnComPrev) {
      btnComPrev.addEventListener("click", async () => {
        const panel = $("community-share-panel");
        const pre = $("community-preview-json");
        const linkGh = $("link-community-github");
        try {
          const data = await api("/api/community/preview");
          if (pre) pre.textContent = JSON.stringify(data.paquete, null, 2);
          if (linkGh && data.url_github_issue) {
            linkGh.href = data.url_github_issue;
            linkGh.classList.remove("hidden");
          }
          if (panel) panel.classList.toggle("hidden");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    if (btnComConf) {
      btnComConf.addEventListener("click", async () => {
        try {
          const res = await api("/api/community/share", {
            method: "POST",
            body: JSON.stringify({ consentimiento: true }),
          });
          showToast(
            res.enviado_http
              ? "¡Gracias! Métricas anónimas enviadas al proyecto."
              : `Reporte anónimo guardado en ${res.archivo_exportado}. Puedes enviarlo vía GitHub Issue.`,
            "ok"
          );
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
  }

  function initSimpleVsAdvancedAndWizard() {
    const btnUx = $("btn-toggle-ux-mode");
    const simpleBar = $("simple-nav-bar");
    const wizardCard = $("wizard-5-card");
    const wizardBody = $("wizard-5-body");
    const wizardLabel = $("wizard-5-step-label");
    const btnPrev = $("btn-wizard-prev");
    const btnNext = $("btn-wizard-next");
    const btnSkip = $("btn-wizard-skip");
    const btnClose = $("btn-wizard-close");
    const btnOpenAdv = $("btn-open-advanced-lab");

    const PASOS_WIZARD = [
      {
        titulo: "1. Hardware local detectado",
        desc: "GuarIdA analiza tu CPU, RAM y GPU para recomendar modelos que funcionen fluidamente sin salir de tu equipo.",
        fase: 1,
      },
      {
        titulo: "2. Motor local (llama-server)",
        desc: "El motor de inferencia se ejecuta 100% en tu equipo. Si falta el binario, puedes aprovisionarlo aquí mismo.",
        fase: 1,
      },
      {
        titulo: "3. Modelo recomendado",
        desc: "Descarga un modelo verificado con SHA-256 en Hardware y Descargas (o salta este paso si ya tienes uno).",
        fase: 1,
      },
      {
        titulo: "4. Tus proyectos y documentos",
        desc: "Indexa carpetas o documentos para que el chat responda con citas reales de tus archivos.",
        fase: 4,
      },
      {
        titulo: "5. Listo para chatear",
        desc: "Todo preparado. Puedes empezar una conversación local en Chat e IDE cuando quieras.",
        fase: 4,
      },
    ];

    let wizardStep = 0;
    let uxMode = "simple";
    try {
      uxMode = localStorage.getItem("guarida_ux_mode") === "avanzado" ? "avanzado" : "simple";
    } catch (_) {}

    function renderWizardStep() {
      if (!wizardBody || !wizardLabel) return;
      const p = PASOS_WIZARD[wizardStep] || PASOS_WIZARD[0];
      wizardLabel.textContent = `Paso ${wizardStep + 1} de ${PASOS_WIZARD.length}`;
      wizardBody.innerHTML =
        `<div style="font-weight:600;color:var(--text-primary);margin-bottom:4px;">${esc(p.titulo)}</div>` +
        `<div>${esc(p.desc)}</div>`;
      if (btnPrev) btnPrev.disabled = wizardStep === 0;
      if (btnNext) {
        btnNext.textContent = wizardStep === PASOS_WIZARD.length - 1 ? "Ir al Chat" : "Siguiente paso";
      }
    }

    function applyUxMode(mode) {
      uxMode = mode === "avanzado" ? "avanzado" : "simple";
      try {
        localStorage.setItem("guarida_ux_mode", uxMode);
      } catch (_) {}
      if (btnUx) {
        btnUx.textContent = uxMode === "simple" ? "Modo: Simple" : "Modo: Avanzado";
      }
      if (simpleBar) {
        simpleBar.classList.add("hidden");
      }
      updateConfigToggleButton(state.currentPhase !== 4);
    }

    if (btnUx) {
      btnUx.addEventListener("click", () => {
        applyUxMode(uxMode === "simple" ? "avanzado" : "simple");
      });
    }
    if (btnOpenAdv) {
      btnOpenAdv.addEventListener("click", () => {
        applyUxMode("avanzado");
        openPhase(2, true, true);
      });
    }

    const MAPA_SIMPLE = {
      chat: 4,
      documentos: 5,
      proyectos: 4,
      modelos: 1,
      ajustes: 1,
    };

    if (simpleBar) {
      simpleBar.querySelectorAll("[data-simple-view]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const view = btn.getAttribute("data-simple-view");
          simpleBar.querySelectorAll(".simple-nav-btn").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          if (view === "inicio") {
            if (wizardCard) {
              wizardCard.classList.remove("hidden");
              renderWizardStep();
            }
            return;
          }
          if (wizardCard) wizardCard.classList.add("hidden");
          const targetPhase = MAPA_SIMPLE[view];
          if (targetPhase) openPhase(targetPhase, true, true);
        });
      });
    }

    if (btnPrev) {
      btnPrev.addEventListener("click", () => {
        if (wizardStep > 0) {
          wizardStep -= 1;
          renderWizardStep();
        }
      });
    }
    if (btnSkip) {
      btnSkip.addEventListener("click", () => {
        if (wizardStep < PASOS_WIZARD.length - 1) {
          wizardStep += 1;
          renderWizardStep();
        } else if (wizardCard) {
          wizardCard.classList.add("hidden");
          openPhase(4, true, true);
        }
      });
    }
    if (btnNext) {
      btnNext.addEventListener("click", () => {
        if (wizardStep < PASOS_WIZARD.length - 1) {
          wizardStep += 1;
          renderWizardStep();
        } else {
          if (wizardCard) wizardCard.classList.add("hidden");
          openPhase(4, true, true);
        }
      });
    }
    if (btnClose) {
      btnClose.addEventListener("click", () => {
        if (wizardCard) wizardCard.classList.add("hidden");
        openPhase(4, true, true);
      });
    }

    applyUxMode(uxMode);
    renderWizardStep();
  }

  function initCollapsibleSections() {
    const STORAGE_KEY = "guarida_collapsed_sections_v1";
    let savedMap = {};
    try {
      savedMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {};
    } catch (_) {
      savedMap = {};
    }
    const saveState = () => {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(savedMap));
      } catch (_) {}
    };

    const selectorCards = [
      "#phase-1 .phase-body > .card",
      "#phase-1 .downloads-section",
      "#phase-2 .phase-body > .card",
      "#phase-2 .downloads-section",
      "#phase-3 .phase-body .card",
      "#phase-5 .phase-body .card",
    ].join(", ");

    const cards = document.querySelectorAll(selectorCards);
    cards.forEach((card, idx) => {
      if (card.tagName === "DETAILS") return;
      if (card.dataset.collapsibleReady === "1") return;
      const header =
        card.querySelector(":scope > .card-header") ||
        card.querySelector(":scope > .subview-toolbar") ||
        card.querySelector(":scope > .row-between") ||
        card.querySelector(":scope > h2, :scope > h3, :scope > h4");
      if (!header) return;
      const heading = header.matches("h2, h3, h4")
        ? header
        : header.querySelector("h2, h3, h4");
      if (!heading) return;

      const phaseEl = card.closest(".phase-page");
      const phaseId = phaseEl?.id || "global";
      const titleSlug = (heading.textContent || `sec_${idx}`)
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .slice(0, 48);
      const secKey = card.id || `${phaseId}:${titleSlug}`;

      card.dataset.collapsibleReady = "1";
      card.classList.add("collapsible-card");
      header.classList.add("collapsible-header");
      heading.classList.add("collapsible-heading");
      header.setAttribute("role", "button");
      header.setAttribute("tabindex", "0");

      const applyCollapsed = (collapsed) => {
        card.classList.toggle("collapsible-collapsed", collapsed);
        header.setAttribute("aria-expanded", collapsed ? "false" : "true");
      };

      applyCollapsed(Boolean(savedMap[secKey]));

      const toggle = () => {
        const next = !card.classList.contains("collapsible-collapsed");
        applyCollapsed(next);
        savedMap[secKey] = next;
        saveState();
      };

      header.addEventListener("click", (ev) => {
        if (ev.target.closest("button, a, input, select, textarea, label, summary")) return;
        toggle();
      });
      header.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          if (ev.target.closest("button, a, input, select, textarea, label, summary")) return;
          ev.preventDefault();
          toggle();
        }
      });
    });

    // Fase 4: hacer clic en el titulo "Fuentes" para contraer/expandir el panel lateral
    const sourcesTitle = document.querySelector("#chat-sidebar .sources-card-title");
    const btnCollapseSources = $("btn-collapse-sources");
    if (sourcesTitle && btnCollapseSources && !sourcesTitle.dataset.collapsibleReady) {
      sourcesTitle.dataset.collapsibleReady = "1";
      sourcesTitle.style.cursor = "pointer";
      sourcesTitle.title = "Pulsa para contraer/expandir Fuentes";
      sourcesTitle.addEventListener("click", () => btnCollapseSources.click());
    }
  }

  init();
  initSimpleVsAdvancedAndWizard();
  initCollapsibleSections();
})();
