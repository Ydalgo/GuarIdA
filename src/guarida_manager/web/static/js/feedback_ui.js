/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modal de reporte de fallos y sugerencias con capturas y pegado desde portapapeles */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { $, api, esc, showToast, state } = ctx;

    function wireFeedbackModal() {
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
    }

    return { wireFeedbackModal };
  }

  global.GuarIdAFeedbackUI = { crear };
})(window);
