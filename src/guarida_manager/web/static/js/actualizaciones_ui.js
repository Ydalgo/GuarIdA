/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Banner de actualizaciones de GuarIdA, llama-server y herramientas del bunker */

(function (global) {
  "use strict";

  async function esperarReconexionYRecargar(showToast, intentosMax = 80) {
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

  function construirResumenActualizaciones(guaridaUpd, lista) {
    const partes = [];
    if (guaridaUpd) {
      const alcance =
        guaridaUpd.tipo_reinicio === "interfaz"
          ? " · recargará interfaz"
          : guaridaUpd.tipo_reinicio === "ninguno"
            ? " · sin reinicio"
            : " · reiniciará app";
      partes.push(
        `GuarIdA (${guaridaUpd.version_actual || "?"} → ${guaridaUpd.version_remota || "nueva"}${alcance})`
      );
    }
    for (const h of lista) {
      partes.push(`${h.herramienta} (${h.version_actual || "?"} → ${h.version_remota || "nueva"})`);
    }
    return partes;
  }

  function enlazarBotonGuarida(ctx) {
    const { $, api, refreshStatus, showToast } = ctx;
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
            await esperarReconexionYRecargar(showToast);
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
  }

  function enlazarBotonOtrasHerramientas(ctx, otrasUpd) {
    const { $, api, loadCatalog, loadTools, refreshStatus, showToast, startDownloadPolling, state } = ctx;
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
  }

  function enlazarBotonLlama(ctx) {
    const { $, api, loadCatalog, refreshStatus, showToast } = ctx;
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

  function renderUpdatesBanner(ctx, actualizaciones, bunkerCerrado) {
    const { $, esc, state, syncRightActivityState } = ctx;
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
    const partesResumen = construirResumenActualizaciones(guaridaUpd, lista);
    const radarHtml = radar.length
      ? `<div class="muted-text" style="font-size:11.5px;margin-top:4px;">Radar de estrategias activas: ${radar.map((n) => `<a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.nombre)}</a>`).join(" · ")}</div>`
      : "";
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <div class="row-between" style="gap:10px;flex-wrap:wrap;">
        <div>
          <span>&#9889; <strong>${partesResumen.length ? "Actualizaciones detectadas:" : "Radar tecnológico online:"}</strong> ${esc(partesResumen.join(" · ") || "Herramientas al día")}</span>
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
    enlazarBotonGuarida(ctx);
    enlazarBotonOtrasHerramientas(ctx, otrasUpd);
    enlazarBotonLlama(ctx);
  }

  function crear(ctx) {
    return {
      renderUpdatesBanner: (actualizaciones, bunkerCerrado) =>
        renderUpdatesBanner(ctx, actualizaciones, bunkerCerrado),
    };
  }

  global.GuarIdAActualizacionesUI = { crear };
})(window);
