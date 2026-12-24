/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Navegacion Simple vs Avanzado, asistente de 5 pasos y secciones colapsables */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      esc,
      openPhase,
      state,
      updateConfigToggleButton,
    } = ctx;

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

    return {
      initSimpleVsAdvancedAndWizard,
      initCollapsibleSections,
    };
  }

  global.GuarIdANavegacionUI = { crear };
})(window);
