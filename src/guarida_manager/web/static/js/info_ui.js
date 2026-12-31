/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Control de la vista central integrada 'Info' dentro del mismo espacio que las fases. */
(function (global) {
  "use strict";

  let ultimaFaseId = "phase-5";

  function abrirInfo() {
    const infoSec = document.getElementById("phase-info");
    if (!infoSec) return;
    const paginas = document.querySelectorAll(".phase-page");
    paginas.forEach((sec) => {
      if (sec.id !== "phase-info" && sec.classList.contains("active")) {
        ultimaFaseId = sec.id;
      }
      sec.classList.remove("active");
    });
    infoSec.classList.add("active");
    const pill = document.getElementById("topbar-phase-pill");
    if (pill) {
      pill.dataset.prevText = pill.textContent || "";
      pill.textContent = "Info · Acerca de GuarIdA";
    }
    const btn = document.getElementById("btn-top-info");
    if (btn) {
      btn.classList.remove("btn-ghost");
      btn.classList.add("btn-primary");
    }
  }

  function cerrarInfo() {
    const infoSec = document.getElementById("phase-info");
    if (!infoSec || !infoSec.classList.contains("active")) return;
    infoSec.classList.remove("active");
    const prev = document.getElementById(ultimaFaseId) || document.getElementById("phase-5");
    if (prev) prev.classList.add("active");
    const pill = document.getElementById("topbar-phase-pill");
    if (pill && pill.dataset.prevText) {
      pill.textContent = pill.dataset.prevText;
    }
    const btn = document.getElementById("btn-top-info");
    if (btn) {
      btn.classList.remove("btn-primary");
      btn.classList.add("btn-ghost");
    }
  }

  function wire() {
    const btn = document.getElementById("btn-top-info");
    if (!btn || btn._infoWired) return;
    btn._infoWired = true;
    btn.addEventListener("click", () => {
      const infoSec = document.getElementById("phase-info");
      if (infoSec?.classList.contains("active")) cerrarInfo();
      else abrirInfo();
    });
    document.getElementById("btn-info-back")?.addEventListener("click", cerrarInfo);
    document.getElementById("btn-info-back-footer")?.addEventListener("click", cerrarInfo);
    // Si el usuario navega a otra fase desbloqueada, restaurar estilo del boton Info sin dejar lienzo en blanco
    document.addEventListener("click", (ev) => {
      const target = ev.target && ev.target.closest ? ev.target.closest("[data-go-phase], .book-phase-item, #btn-toggle-phases") : null;
      if (!target) return;
      if (target.classList?.contains("is-locked") || target.hasAttribute("disabled")) return;
      const infoSec = document.getElementById("phase-info");
      if (infoSec?.classList.contains("active")) {
        infoSec.classList.remove("active");
        btn.classList.remove("btn-primary");
        btn.classList.add("btn-ghost");
        // Garantizar que al menos una fase quede activa si el clic no activo ninguna
        setTimeout(() => {
          if (!document.querySelector(".phase-page.active")) {
            document.getElementById(ultimaFaseId)?.classList.add("active");
          }
        }, 0);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wire);
  } else {
    wire();
  }

  global.GuarIdAInfoUI = { abrirInfo, cerrarInfo };
})(window);
