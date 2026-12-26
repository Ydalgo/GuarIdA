/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de busqueda remota de modelos (Hugging Face / Ollama) con puntuacion de fiabilidad. */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { $, api, esc, loadCatalog, showToast, startDownloadPolling, state } = ctx;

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

    return { ejecutarBusquedaRemotaModelos };
  }

  global.GuarIdABusquedaModelosUI = { crear };
})(window);
