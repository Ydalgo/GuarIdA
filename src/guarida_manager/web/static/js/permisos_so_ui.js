/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Barra y aprobacion de permisos del sistema operativo */

(function (global) {
  "use strict";

  function crearTarjetaPermiso(ctx, sol, onRefresh) {
    const { api, appendChatMessage, showToast } = ctx;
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
          appendChatMessage(
            "assistant",
            `**Permiso SO aprobado [${sol.solicitud_id}]**: ${resSol.detalle_resultado || "Ejecutado"}${outTxt}`,
            [],
            null
          );
        } else {
          showToast(`Solicitud ${resSol.estado}: ${resSol.detalle_resultado || "Denegada"}`, "warning");
        }
      } catch (err) {
        showToast(err.message || "Error al aprobar permiso SO.", "error");
      } finally {
        await onRefresh();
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
        await onRefresh();
      }
    });

    actions.appendChild(btnApprove);
    actions.appendChild(btnDeny);
    card.appendChild(actions);
    return card;
  }

  function renderOsPermissionsBar(ctx, items, onRefresh) {
    const bar = ctx.$("os-permissions-bar");
    if (!bar) return;
    const pendientes = (Array.isArray(items) ? items : []).filter((s) => s && s.estado === "pendiente");
    if (!pendientes.length) {
      bar.innerHTML = "";
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    bar.innerHTML = "";
    pendientes.forEach((sol) => bar.appendChild(crearTarjetaPermiso(ctx, sol, onRefresh)));
  }

  function crear(ctx) {
    async function refreshOsPermissions() {
      try {
        const data = await ctx.api("/api/os/permissions?pendientes=1");
        renderOsPermissionsBar(ctx, data.solicitudes || [], refreshOsPermissions);
      } catch {
        /* ignorar si aun no autenticado */
      }
    }
    return {
      renderOsPermissionsBar: (items) => renderOsPermissionsBar(ctx, items, refreshOsPermissions),
      refreshOsPermissions,
    };
  }

  global.GuarIdAPermisosSoUI = { crear };
})(window);
