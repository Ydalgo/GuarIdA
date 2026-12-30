/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de layout, tema, paneles laterales, splitters, toasts/errores humanos y ticker IA. */

(function (global) {
  "use strict";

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

  function showToast(ctx, msg, tipo = "info") {
    const cont = ctx.$("toast-container");
    if (!cont) return;
    const el = document.createElement("div");
    el.className = `toast toast-${tipo}`;
    if (tipo === "error") {
      const h = formatHumanError(msg);
      el.classList.add("toast-human-error");
      el.innerHTML =
        `<div><strong>Qué pasó:</strong> ${ctx.esc(h.que)}</div>` +
        `<div><strong>Por qué:</strong> ${ctx.esc(h.porque)}</div>` +
        `<div><strong>Qué hacer:</strong> ${ctx.esc(h.hacer)}</div>` +
        `<details><summary>Detalles técnicos</summary><div>${ctx.esc(h.detalles)}</div></details>`;
      cont.appendChild(el);
      setTimeout(() => el.remove(), 7500);
      return;
    }
    el.textContent = msg;
    cont.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function applyTheme(ctx, themeName) {
    const next = themeName === "dark" ? "dark" : "light";
    ctx.state.theme = next;
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("guarida_theme", next);
    } catch (_) {}
    const iconEl = ctx.$("theme-icon");
    const lblEl = ctx.$("theme-label");
    if (iconEl) iconEl.innerHTML = next === "dark" ? "&#9728;" : "&#9790;";
    if (lblEl) lblEl.textContent = next === "dark" ? "Claro" : "Oscura";
  }

  function setLeftRailVisible($, visible) {
    const rail = $("book-rail") || document.querySelector(".book-rail");
    const split = $("splitter-left");
    const btn = $("btn-toggle-left-rail");
    if (rail) rail.classList.toggle("hidden", !visible);
    if (split) split.classList.toggle("hidden", !visible);
    if (btn) btn.classList.toggle("active", visible);
  }

  function setRightActivityVisible(ctx, visible, manual = false) {
    // Columna unificada a la izquierda: mostrar/ocultar la misma columna izquierda.
    if (manual) ctx.state.rightPanelUserClosed = !visible;
    setLeftRailVisible(ctx.$, visible);
    const btn = ctx.$("btn-toggle-activity");
    if (btn) btn.classList.toggle("active", visible);
  }

  function initIndependentZoom($) {
    const applyZoom = (el, valEl, key, delta) => {
      if (!el) return;
      let cur = 100;
      try { cur = Number(localStorage.getItem(key) || 100) || 100; } catch (_) {}
      const next = Math.max(70, Math.min(150, cur + delta));
      try { localStorage.setItem(key, String(next)); } catch (_) {}
      el.style.zoom = `${next}%`;
      if (valEl) valEl.textContent = `${next}%`;
    };
    const leftEl = $("book-rail");
    const leftVal = $("zoom-left-val");
    const centerEl = $("book-stage");
    const centerVal = $("zoom-center-val");
    applyZoom(leftEl, leftVal, "guarida_zoom_left", 0);
    applyZoom(centerEl, centerVal, "guarida_zoom_center", 0);
    $("btn-zoom-left-out")?.addEventListener("click", () => applyZoom(leftEl, leftVal, "guarida_zoom_left", -10));
    $("btn-zoom-left-in")?.addEventListener("click", () => applyZoom(leftEl, leftVal, "guarida_zoom_left", 10));
    $("btn-zoom-center-out")?.addEventListener("click", () => applyZoom(centerEl, centerVal, "guarida_zoom_center", -10));
    $("btn-zoom-center-in")?.addEventListener("click", () => applyZoom(centerEl, centerVal, "guarida_zoom_center", 10));
  }

  function initWorkbenchSplitters($) {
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
          const maxLeft = Math.max(440, Math.round(window.innerWidth * 0.5));
          const clamped = isRight ? Math.max(260, Math.min(maxLeft, nextW)) : Math.max(200, Math.min(maxLeft, nextW));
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
    initIndependentZoom($);
  }

  function updateConfigToggleButton(ctx, visible) {
    const btn = ctx.$("btn-toggle-phases");
    if (!btn) return;
    const { state } = ctx;
    const enConfig = typeof visible === "boolean" ? visible : state.currentPhase !== 5;
    btn.classList.toggle("active", enConfig);
    const fases = state.book?.fases || [];
    const doneVisibles = fases.filter((f) => f.completada).length;
    const totalVisibles = fases.length || 5;
    const locales = (state.models || []).filter((m) => m.en_disco && m.categoria !== "embedding");
    const calCount = locales.filter((m) => {
      const af = m.afinamiento || {};
      return af.precision_pct != null && af.tok_s_medido && Number(af.tok_s_medido) > 0 && Boolean(m.cam_ficha);
    }).length;
    const progTxt = state.book ? `${doneVisibles}/${totalVisibles}` : "5";
    const calSuffix = locales.length > 0 ? ` · ${calCount}/${locales.length} cal.` : "";
    btn.innerHTML = enConfig ? `&larr; Volver al Chat` : `&#9881; Configuración (${progTxt}${calSuffix})`;
    btn.title = enConfig
      ? "Volver a la vista de Chat"
      : `Fases completadas: ${progTxt}${locales.length > 0 ? ` · Modelos 3-en-1 calibrados: ${calCount}/${locales.length}` : ""}`;
  }

  function crear(ctx) {
    const { $, api, esc, state } = ctx;
    let _aiMilestoneLastFetch = 0;
    let _aiMilestoneCurrent = null;

    async function refreshAiMilestoneTicker(forceNext = false) {
      const el = $("right-ai-milestone-banner");
      if (!el) return;
      const now = Date.now();
      if (!forceNext && _aiMilestoneCurrent && (now - _aiMilestoneLastFetch) < 18000) return;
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
      } catch (_) {}
    }

    function syncRightActivityState(activeDownloadsCount, activeCalCount) {
      if (typeof activeDownloadsCount === "number" && Number.isFinite(activeDownloadsCount)) {
        state._activeDlCount = Math.max(0, activeDownloadsCount);
      }
      if (typeof activeCalCount === "number" && Number.isFinite(activeCalCount)) {
        state._activeCalCount = Math.max(0, activeCalCount);
      }
      const dlCount = Number(state._activeDlCount || 0);
      const calCount = Number(state._activeCalCount || 0);
      const dlHidden = $("global-download-banner")?.classList.contains("hidden");
      const updHidden = $("updates-live-banner")?.classList.contains("hidden");
      const detailHidden = $("right-model-detail")?.classList.contains("hidden") !== false;
      const hasContent = !dlHidden || !updHidden || !detailHidden;
      const emptyEl = $("right-activity-empty");
      if (emptyEl) emptyEl.classList.toggle("hidden", hasContent);
      const milestoneEl = $("right-ai-milestone-banner");
      if (milestoneEl) {
        milestoneEl.classList.remove("hidden");
        refreshAiMilestoneTicker(false);
      }
      const count = dlCount + calCount || (!dlHidden ? 1 : 0) + (!updHidden ? 1 : 0);
      const badge = $("activity-count-badge");
      if (badge) {
        badge.textContent = String(count);
        badge.className = `badge ${count > 0 ? "badge-indigo" : "badge-muted"}`;
      }
      const summaryEl = $("queue-by-log-summary");
      if (summaryEl) {
        const partes = [];
        if (dlCount > 0) partes.push(`${dlCount} descarga(s) → 🪟 Descargas`);
        if (calCount > 0) partes.push(`${calCount} test(s) → 🪟 Afinamiento`);
        summaryEl.textContent = partes.length
          ? `En curso: ${partes.join(" · ")}`
          : "En curso: 0 actividades. Abre cualquier log en su ventana independiente.";
      }
      if (dlCount > 0 && !state.rightPanelUserClosed) {
        setRightActivityVisible(ctx, true, false);
      }
    }

    return {
      formatHumanError,
      showToast: (msg, tipo = "info") => showToast(ctx, msg, tipo),
      applyTheme: (themeName) => applyTheme(ctx, themeName),
      setLeftRailVisible: (visible) => setLeftRailVisible($, visible),
      setRightActivityVisible: (visible, manual = false) => setRightActivityVisible(ctx, visible, manual),
      refreshAiMilestoneTicker,
      syncRightActivityState,
      initWorkbenchSplitters: () => initWorkbenchSplitters($),
      updateConfigToggleButton: (visible) => updateConfigToggleButton(ctx, visible),
      setPhasesRailVisible: (visible) => {
        const enConfig = state.currentPhase !== 5;
        document.body.classList.toggle("workspace-clean-mode", !(visible || enConfig));
        setLeftRailVisible($, visible);
        updateConfigToggleButton(ctx, enConfig);
      },
    };
  }

  global.GuarIdALayoutUI = { crear };
})(window);
