/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Carga y renderizado de herramientas del bunker (Fase 1/3) */

(function (global) {
  "use strict";

  function actualizarBotonesHerramientas(ctx, bunkerCerrado, pendientesUpd) {
    const { $, state } = ctx;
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
    if (!dlAllBtn) return;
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

  function renderTarjetaHerramienta(esc, t, upd) {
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
  }

  function renderPhase3Tools(ctx) {
    const { $, api, esc, loadBook, showToast, startDownloadPolling, state } = ctx;
    const grid = $("phase3-tools-grid");
    if (!grid) return;
    const bunkerCerrado = state.status?.bunker?.cerrado !== false;
    const listaUpd = state.status?.actualizaciones?.herramientas || [];
    const updMap = new Map(listaUpd.map((u) => [u.herramienta, u]));
    const pendientesUpd = listaUpd.filter((u) => u.hay_actualizacion);

    actualizarBotonesHerramientas(ctx, bunkerCerrado, pendientesUpd);
    grid.innerHTML = state.tools
      .map((t) => renderTarjetaHerramienta(esc, t, updMap.get(t.id)))
      .join("");

    grid.querySelectorAll(".btn-dl-tool").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tid = btn.getAttribute("data-tool");
        btn.disabled = true;
        showToast(`Descargando '${tid}'...`, "info");
        if (typeof startDownloadPolling === "function") startDownloadPolling();
        try {
          const res = await api("/api/tools/download", {
            method: "POST",
            body: JSON.stringify({ herramienta_id: tid }),
          });
          state.tools = res.herramientas || [];
          renderPhase3Tools(ctx);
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

  function crear(ctx) {
    async function loadTools() {
      const data = await ctx.api("/api/tools");
      ctx.state.tools = data.herramientas || [];
      renderPhase3Tools(ctx);
    }
    return {
      loadTools,
      renderPhase3Tools: () => renderPhase3Tools(ctx),
    };
  }

  global.GuarIdAHerramientasUI = { crear };
})(window);
