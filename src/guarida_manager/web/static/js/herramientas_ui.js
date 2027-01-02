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

  function renderTarjetaMotorEspecializado(esc, m, state) {
    const badge = m.instalado
      ? `<span class="badge badge-emerald">Instalado</span>`
      : m.descargable_auto === false
        ? `<span class="badge badge-amber">Runtime Python</span>`
        : `<span class="badge badge-muted">Motor especializado</span>`;
    const formatos = Array.isArray(m.formatos) ? m.formatos.join(", ").toUpperCase() : "";
    const tipos = Array.isArray(m.tipos_modelo) ? m.tipos_modelo.join(", ") : "";
    const errJob = state?.downloadJobs?.[`motor:${m.id}`];
    const errHtml = errJob?.estado === "error"
      ? `<div class="muted-text" style="color:#b91c1c;font-size:11.5px;margin-top:6px;">✗ Error: ${esc(errJob.mensaje || "")}</div>`
      : "";
    const notaNoDl = m.descargable_auto === false && m.motivo_no_descargable
      ? `<div class="muted-text" style="font-size:11px;margin-top:4px;color:#b45309;">ℹ ${esc(m.motivo_no_descargable)}</div>`
      : "";
    const btnDescarga = m.instalado
      ? `<span class="muted-text">Listo en búnker</span>`
      : m.descargable_auto === false
        ? `<button class="btn btn-outline btn-xs" type="button" disabled title="${esc(m.motivo_no_descargable || "Sin binario C++ descargable")}">Sin binario oficial</button>`
        : `<button class="btn btn-primary btn-xs btn-dl-motor-esp" data-motor-id="${esc(m.id)}" type="button" title="Descargar última release oficial desde ${esc(m.repo_origen || "GitHub")}">Descargar motor</button>`;
    return `
      <div class="dl-card">
        <div class="dl-card-head">
          <strong>${esc(m.nombre || m.id)}</strong>
          ${badge}
        </div>
        <div class="muted-text">${esc(m.descripcion || "")}</div>
        <div class="muted-text" style="font-size:11px;margin-top:4px;">Tipos: ${esc(tipos)} · Formatos: ${esc(formatos)} · Repo: ${esc(m.repo_origen || "-")}</div>
        ${notaNoDl}
        ${errHtml}
        <div class="row-between" style="margin-top:8px;gap:6px;flex-wrap:wrap;">
          <button class="btn btn-outline btn-xs btn-plan-motor-esp" data-motor-id="${esc(m.id)}" type="button" title="Ver plan de optimización hardware y batería de tests">Plan HW</button>
          ${btnDescarga}
        </div>
      </div>
    `;
  }

  function renderPhase3Tools(ctx) {
    const { $, api, esc, loadBook, showToast, startDownloadPolling, state } = ctx;
    const grid = $("phase3-tools-grid");
    if (!grid) return;
    const bunkerCerrado = state.status?.bunker?.modo === "cerrado" || (
      !state.status?.bunker?.modo && state.status?.bunker?.cerrado !== false
    );
    const listaUpd = state.status?.actualizaciones?.herramientas || [];
    const updMap = new Map(listaUpd.map((u) => [u.herramienta, u]));
    const pendientesUpd = listaUpd.filter((u) => u.hay_actualizacion);

    actualizarBotonesHerramientas(ctx, bunkerCerrado, pendientesUpd);
    const tarjetasBase = (state.tools || []).map((t) => renderTarjetaHerramienta(esc, t, updMap.get(t.id)));
    const motoresEsp = (state.motoresEspecializados || []).filter((m) => m && m.id !== "llama-server");
    const tarjetasMotores = motoresEsp.map((m) => renderTarjetaMotorEspecializado(esc, m, state));
    grid.innerHTML = [...tarjetasBase, ...tarjetasMotores].join("");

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

    grid.querySelectorAll(".btn-dl-motor-esp").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-motor-id");
        if (!mid) return;
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "Descargando...";
        showToast(`Descargando motor '${mid}'...`, "info");
        if (typeof startDownloadPolling === "function") startDownloadPolling();
        try {
          const res = await api("/api/motores/descargar", {
            method: "POST",
            body: JSON.stringify({ motor_id: mid }),
          });
          const dataMot = await api("/api/motores");
          state.motoresEspecializados = dataMot.motores || [];
          renderPhase3Tools(ctx);
          showToast(`Motor '${mid}' instalado (${res?.tag_name || "latest"}).`, "ok");
        } catch (err) {
          state.downloadJobs = state.downloadJobs || {};
          state.downloadJobs[`motor:${mid}`] = {
            modelo_id: `motor:${mid}`,
            nombre: mid,
            estado: "error",
            mensaje: err.message || String(err),
          };
          showToast(`Error descargando '${mid}': ${err.message || err}`, "err");
          renderPhase3Tools(ctx);
        }
      });
    });

    grid.querySelectorAll(".btn-plan-motor-esp").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-motor-id");
        if (!mid) return;
        try {
          const res = await api("/api/motores/plan-barrido", {
            method: "POST",
            body: JSON.stringify({ motor_id: mid, tamano_gb: 2.0 }),
          });
          const etapas = (res?.plan_barrido || []).map((p) => p.etapa).join(", ");
          const tests = (res?.bateria_tests || []).map((t) => t.nombre).join(" · ");
          showToast(`Plan ${mid}: [${etapas}] | Tests: ${tests}`, "info");
        } catch (err) {
          showToast(`Error consultando plan HW de '${mid}': ${err.message || err}`, "err");
        }
      });
    });
  }

  function crear(ctx) {
    async function loadTools() {
      const [dataTools, dataMotores] = await Promise.all([
        ctx.api("/api/tools"),
        ctx.api("/api/motores").catch(() => ({ motores: [] })),
      ]);
      ctx.state.tools = dataTools.herramientas || [];
      ctx.state.motoresEspecializados = dataMotores.motores || [];
      renderPhase3Tools(ctx);
    }
    return {
      loadTools,
      renderPhase3Tools: () => renderPhase3Tools(ctx),
    };
  }

  global.GuarIdAHerramientasUI = { crear };
})(window);
