/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Navegacion Simple vs Avanzado, asistente de 5 pasos y secciones colapsables */

(function (global) {
  "use strict";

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
      fase: 5,
    },
    {
      titulo: "5. Listo para chatear",
      desc: "Todo preparado. Puedes empezar una conversación local en Chat e IDE cuando quieras.",
      fase: 5,
    },
  ];

  const MAPA_SIMPLE = { chat: 5, documentos: 4, proyectos: 5, modelos: 1, ajustes: 1 };

  const COLLAPSIBLE_SELECTORS = [
    "#phase-1 .phase-body > .card",
    "#phase-1 .downloads-section",
    "#phase-2 .phase-body > .card",
    "#phase-2 .downloads-section",
    "#phase-3 .phase-body .card",
    "#phase-4 .phase-body .card",
  ].join(", ");

  function renderWizardStep(ctx, step) {
    const { $, esc } = ctx;
    const wizardBody = $("wizard-5-body");
    const wizardLabel = $("wizard-5-step-label");
    if (!wizardBody || !wizardLabel) return;
    const p = PASOS_WIZARD[step] || PASOS_WIZARD[0];
    wizardLabel.textContent = `Paso ${step + 1} de ${PASOS_WIZARD.length}`;
    wizardBody.innerHTML =
      `<div style="font-weight:600;color:var(--text-primary);margin-bottom:4px;">${esc(p.titulo)}</div>` +
      `<div>${esc(p.desc)}</div>`;
    const btnPrev = $("btn-wizard-prev");
    const btnNext = $("btn-wizard-next");
    if (btnPrev) btnPrev.disabled = step === 0;
    if (btnNext) btnNext.textContent = step === PASOS_WIZARD.length - 1 ? "Ir al Chat" : "Siguiente paso";
  }

  function initSimpleVsAdvancedAndWizard(ctx) {
    const { $, openPhase, state, updateConfigToggleButton } = ctx;
    const btnUx = $("btn-toggle-ux-mode");
    const simpleBar = $("simple-nav-bar");
    const wizardCard = $("wizard-5-card");
    let wizardStep = 0;
    let uxMode = "simple";
    try {
      uxMode = localStorage.getItem("guarida_ux_mode") === "avanzado" ? "avanzado" : "simple";
    } catch (_) {}

    const applyUxMode = (mode) => {
      uxMode = mode === "avanzado" ? "avanzado" : "simple";
      try { localStorage.setItem("guarida_ux_mode", uxMode); } catch (_) {}
      if (btnUx) btnUx.textContent = uxMode === "simple" ? "Modo: Simple" : "Modo: Avanzado";
      if (simpleBar) simpleBar.classList.add("hidden");
      updateConfigToggleButton(state.currentPhase !== 5);
    };

    const avanzarOFinalizar = () => {
      if (wizardStep < PASOS_WIZARD.length - 1) {
        wizardStep += 1;
        renderWizardStep(ctx, wizardStep);
      } else {
        if (wizardCard) wizardCard.classList.add("hidden");
        openPhase(5, true, true);
      }
    };

    btnUx?.addEventListener("click", () => applyUxMode(uxMode === "simple" ? "avanzado" : "simple"));
    $("btn-open-advanced-lab")?.addEventListener("click", () => {
      applyUxMode("avanzado");
      openPhase(2, true, true);
    });
    $("btn-wizard-prev")?.addEventListener("click", () => {
      if (wizardStep > 0) {
        wizardStep -= 1;
        renderWizardStep(ctx, wizardStep);
      }
    });
    $("btn-wizard-skip")?.addEventListener("click", avanzarOFinalizar);
    $("btn-wizard-next")?.addEventListener("click", avanzarOFinalizar);
    $("btn-wizard-close")?.addEventListener("click", () => {
      if (wizardCard) wizardCard.classList.add("hidden");
      openPhase(5, true, true);
    });

    simpleBar?.querySelectorAll("[data-simple-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const view = btn.getAttribute("data-simple-view");
        simpleBar.querySelectorAll(".simple-nav-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        if (view === "inicio") {
          if (wizardCard) {
            wizardCard.classList.remove("hidden");
            renderWizardStep(ctx, wizardStep);
          }
          return;
        }
        if (wizardCard) wizardCard.classList.add("hidden");
        const targetPhase = MAPA_SIMPLE[view];
        if (targetPhase) openPhase(targetPhase, true, true);
      });
    });

    applyUxMode(uxMode);
    renderWizardStep(ctx, wizardStep);
  }

  function configurarTarjetaColapsable(card, idx, savedMap, saveState) {
    if (card.tagName === "DETAILS" || card.dataset.collapsibleReady === "1") return;
    const header =
      card.querySelector(":scope > .card-header") ||
      card.querySelector(":scope > .subview-toolbar") ||
      card.querySelector(":scope > .row-between") ||
      card.querySelector(":scope > h2, :scope > h3, :scope > h4");
    if (!header) return;
    const heading = header.matches("h2, h3, h4") ? header : header.querySelector("h2, h3, h4");
    if (!heading) return;

    const phaseId = card.closest(".phase-page")?.id || "global";
    const titleSlug = (heading.textContent || `sec_${idx}`).trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").slice(0, 48);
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
    const toggle = () => {
      const next = !card.classList.contains("collapsible-collapsed");
      applyCollapsed(next);
      savedMap[secKey] = next;
      saveState();
      if (!next) {
        card.dispatchEvent(new CustomEvent("guarida:section-expanded", { bubbles: true, detail: { id: card.id || "", secKey } }));
      }
    };
    const ignorar = (t) => t.closest("button, a, input, select, textarea, label, summary");

    applyCollapsed(Boolean(savedMap[secKey]));
    header.addEventListener("click", (ev) => { if (!ignorar(ev.target)) toggle(); });
    header.addEventListener("keydown", (ev) => {
      if ((ev.key === "Enter" || ev.key === " ") && !ignorar(ev.target)) {
        ev.preventDefault();
        toggle();
      }
    });
  }

  function initCollapsibleSections($) {
    const STORAGE_KEY = "guarida_collapsed_sections_v1";
    let savedMap = {};
    try { savedMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {}; } catch (_) {}
    const saveState = () => {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(savedMap)); } catch (_) {}
    };
    document.querySelectorAll(COLLAPSIBLE_SELECTORS).forEach((card, idx) =>
      configurarTarjetaColapsable(card, idx, savedMap, saveState)
    );
    const sourcesTitle = document.querySelector("#chat-sidebar .sources-card-title");
    const btnCollapseSources = $("btn-collapse-sources");
    if (sourcesTitle && btnCollapseSources && !sourcesTitle.dataset.collapsibleReady) {
      sourcesTitle.dataset.collapsibleReady = "1";
      sourcesTitle.style.cursor = "pointer";
      sourcesTitle.title = "Pulsa para contraer/expandir Fuentes";
      sourcesTitle.addEventListener("click", () => btnCollapseSources.click());
    }
  }

  function crear(ctx) {
    return {
      initSimpleVsAdvancedAndWizard: () => initSimpleVsAdvancedAndWizard(ctx),
      initCollapsibleSections: () => initCollapsibleSections(ctx.$),
    };
  }

  global.GuarIdANavegacionUI = { crear };
})(window);
