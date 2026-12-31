/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Estado global de motor/bunker, hardware de Fase 1, tuning SO e idioma */

(function (global) {
  "use strict";

  function actualizarControlesBunker($, status, bunkerCerrado) {
    const bunkerObj = status.bunker || {};
    const modoBunker = bunkerObj.modo || (bunkerCerrado ? "cerrado" : "abierto");
    const esCerradoPuro = modoBunker === "cerrado";
    const esAutorizable = modoBunker === "autorizable";
    const topBunkerBtn = $("btn-bunker-toggle-top");
    if (topBunkerBtn) {
      const nextCls = esCerradoPuro
        ? "pill pill-offline bunker-pill-btn"
        : esAutorizable
          ? "pill pill-indigo bunker-pill-btn"
          : "pill pill-bunker-open bunker-pill-btn";
      if (topBunkerBtn.className !== nextCls) topBunkerBtn.className = nextCls;
      topBunkerBtn.title = esCerradoPuro
        ? "Búnker CERRADO (100% offline). Clic para cambiar a Búnker Autorizable."
        : esAutorizable
          ? "Búnker AUTORIZABLE: permanece cerrado y pide permiso puntual por acción, cerrándose al terminar. Clic para abrir en modo desarrollo."
          : "Búnker ABIERTO (red habilitada). Clic para volver a cerrar (100% offline).";
      const lbl = $("bunker-top-label");
      const targetTxt = esCerradoPuro ? "Búnker: Cerrado" : esAutorizable ? "Búnker: Autorizable" : "Búnker: Abierto";
      if (!lbl || lbl.textContent !== targetTxt) {
        const dotCls = esCerradoPuro ? "dot-emerald" : esAutorizable ? "dot-cyan" : "dot-amber";
        topBunkerBtn.innerHTML = `<span class="dot ${dotCls}"></span> <span id="bunker-top-label">${targetTxt}</span>`;
      }
    }
    const p7Badge = $("phase7-bunker-badge");
    if (p7Badge) {
      p7Badge.className = esCerradoPuro ? "badge badge-emerald" : esAutorizable ? "badge badge-indigo" : "badge badge-amber";
      p7Badge.textContent = esCerradoPuro
        ? "Búnker cerrado · 100% Offline"
        : esAutorizable
          ? "Búnker autorizable · Permiso por acción"
          : "Búnker abierto · Desarrollo / Red";
    }
    if ($("bunker-mode-label")) {
      $("bunker-mode-label").textContent = esCerradoPuro
        ? "Cerrado (Offline)"
        : esAutorizable
          ? "Autorizable (Puntual)"
          : "Abierto (Desarrollo)";
    }
    if ($("idle-shutdown-label")) {
      $("idle-shutdown-label").textContent =
        status.cierre_inactividad_activo !== false ? "Activo (30 min)" : "Desactivado (Siempre abierto)";
    }
    const chkWeb = $("chk-web-search");
    if (chkWeb) {
      chkWeb.disabled = esCerradoPuro;
      if (esCerradoPuro) chkWeb.checked = false;
      chkWeb.title = esCerradoPuro
        ? "No se puede consultar a internet mientras el Búnker esté CERRADO."
        : esAutorizable
          ? "Búnker autorizable: pedirá confirmación puntual antes de salir a internet y se cerrará al terminar."
          : "Autorizar consulta a internet para obtener información actualizada";
    }
    const webPill = $("btn-web-auth-pill");
    if (webPill) {
      webPill.classList.toggle("hidden", esCerradoPuro);
      const activoWeb = !esCerradoPuro && Boolean(chkWeb?.checked);
      webPill.textContent = activoWeb ? "🌐 Web: ON" : "🌐 Web: OFF";
      webPill.classList.toggle("pill-active", activoWeb);
    }
    const discEl = $("composer-disclaimer");
    if (discEl) {
      const textoBase = esCerradoPuro
        ? "GuarIdA ejecuta tus modelos 100 % en local. Comprueba siempre las respuestas y referencias citadas. Búnker cerrado: sin acceso a internet."
        : esAutorizable
          ? "GuarIdA ejecuta tus modelos 100 % en local. Búnker autorizable: cualquier salida a internet pedirá permiso explícito y se cerrará al terminar."
          : "GuarIdA ejecuta tus modelos 100 % en local. Búnker abierto: puedes autorizar consultas a internet desde el chat o /web.";
      let txtSpan = discEl.querySelector(".disclaimer-status-text");
      if (!txtSpan) {
        const enlaceExistente = discEl.querySelector("a");
        discEl.textContent = "";
        txtSpan = document.createElement("span");
        txtSpan.className = "disclaimer-status-text";
        discEl.appendChild(txtSpan);
        if (enlaceExistente) {
          discEl.appendChild(document.createTextNode(" · "));
          discEl.appendChild(enlaceExistente);
        }
      }
      txtSpan.textContent = textoBase;
    }
  }

  function actualizarTelemetriaYMotor($, esc, srv, tel, hw) {
    const activo = Boolean(srv.activo || srv.disponible_http);
    const pill = $("server-status-pill");
    const inspBadge = $("inspector-srv-badge");
    const modNombre = srv.modelo_activo_id || (srv.modelo ? srv.modelo.split(/[\\/]/).pop() : "");
    if (pill) {
      pill.className = activo ? "pill pill-active" : "pill pill-muted";
      pill.innerHTML = activo
        ? `<span class="dot dot-emerald"></span> ${esc(modNombre || "MOTOR ACTIVO")}`
        : `<span class="dot dot-muted"></span> MOTOR EN ESPERA`;
    }
    if (inspBadge) {
      inspBadge.className = activo ? "badge badge-emerald" : "badge badge-muted";
      inspBadge.textContent = activo ? "ACTIVO" : "DETENIDO";
    }
    $("srv-model").textContent = modNombre || "--";
    $("srv-endpoint").textContent = srv.base_url || "--";
    $("srv-pid").textContent = srv.pid ? `${srv.pid} (${srv.uptime_segundos || 0}s)` : "--";
    $("srv-ngl-ctx").textContent = srv.n_gpu_layers != null ? `ngl=${srv.n_gpu_layers} | c=${srv.ctx_size || "--"}` : "--";
    $("tel-cpu-cores").textContent = tel.nucleos_cpu ? `(${tel.nucleos_cpu})` : "";
    $("tel-cpu-val").textContent = `${(tel.cpu_pct ?? 0).toFixed(1)}%`;
    $("bar-cpu").style.width = `${Math.min(100, Math.max(0, tel.cpu_pct ?? 0))}%`;
    $("tel-ram-val").textContent = `${(tel.ram_usada_gb ?? 0).toFixed(1)} / ${(tel.ram_total_gb ?? 0).toFixed(1)} GB`;
    $("bar-ram").style.width = `${Math.min(100, Math.max(0, tel.ram_pct ?? 0))}%`;
    const vramTot = tel.vram_total_gb || 0;
    const vramPct = vramTot > 0 ? ((tel.vram_usada_gb || 0) / vramTot) * 100 : 0;
    $("tel-vram-val").textContent = vramTot > 0 ? `${(tel.vram_usada_gb ?? 0).toFixed(1)} / ${vramTot.toFixed(1)} GB` : "CPU Pura";
    $("bar-vram").style.width = `${Math.min(100, Math.max(0, vramPct))}%`;
    $("tel-disk-val").textContent = `${(tel.disco_libre_gb ?? 0).toFixed(1)} GB libres`;
    $("bar-disk").style.width = `${Math.min(100, Math.max(0, tel.disco_pct ?? 0))}%`;
    $("inspector-temp-badge").textContent = tel.temperatura_c != null ? `${tel.temperatura_c.toFixed(1)} °C` : "N/D";
    $("hw-gpu-name").textContent = `${hw.nombre_gpu_principal || "CPU"} (${hw.tipo_gpu_principal || "CPU"})`;
    $("hw-hash").textContent = `SHA: ${(hw.hash_hardware || "").slice(0, 16)}...`;
  }

  function actualizarSelectorParejas($, esc, status, srv) {
    const pairSel = $("pair-select");
    if (!pairSel) return;
    const prevVal = pairSel.value;
    const nextOptionsHtml = (status.parejas_recomendadas || [])
      .map((p) => {
        const tag = p.descargado_gen ? "Listo" : "Descargar al enviar";
        const vel = p.tok_s ? `~${Number(p.tok_s).toFixed(0)} tok/s` : "";
        return `<option value="${esc(p.modelo_gen_id)}" data-emb="${esc(p.modelo_emb_id || "bge-m3-q4")}">${esc(p.modelo_gen_id)} · ${vel} (${tag})</option>`;
      })
      .join("");
    if (pairSel.dataset.optionsHtml !== nextOptionsHtml) {
      pairSel.innerHTML = nextOptionsHtml;
      pairSel.dataset.optionsHtml = nextOptionsHtml;
      if (prevVal && [...pairSel.options].some((o) => o.value === prevVal)) pairSel.value = prevVal;
      else if (srv.modelo_activo_id && [...pairSel.options].some((o) => o.value === srv.modelo_activo_id)) pairSel.value = srv.modelo_activo_id;
    }
    pairSel.title = pairSel.selectedOptions[0]?.textContent || "";
  }

  function renderPhase1Hardware($, esc, hw, tel, tier, motoresRec) {
    const cards = $("phase1-hw-cards");
    const tierBox = $("phase1-tier-box");
    if (!cards || !tierBox) return;
    cards.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-lbl">Procesador (CPU)</div>
        <div class="kpi-val">${esc(hw.nucleos_logicos || tel.nucleos_cpu || "--")} hilos</div>
        <div class="kpi-sub">${esc(hw.nombre_cpu || hw.arquitectura || "Local")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Memoria RAM</div>
        <div class="kpi-val">${(hw.ram_total_gb ?? tel.ram_total_gb ?? 0).toFixed(1)} GB</div>
        <div class="kpi-sub">Uso actual: ${(tel.ram_usada_gb ?? 0).toFixed(1)} GB</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Gráfica (VRAM / GTT)</div>
        <div class="kpi-val">${hw.tiene_aceleracion_gpu ? `${(hw.gtt_disponible_gb ?? 0).toFixed(1)} GB` : "Solo CPU"}</div>
        <div class="kpi-sub">${esc(hw.nombre_gpu_principal || "Sin GPU")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Disco libre</div>
        <div class="kpi-val">${(tel.disco_libre_gb ?? 0).toFixed(1)} GB</div>
        <div class="kpi-sub">Huella: ${esc((hw.hash_hardware || "").slice(0, 12))}</div>
      </div>
    `;
    const mp = motoresRec?.motor_principal;
    const motorHtml = mp
      ? `<div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border-subtle);font-size:12.5px;">
           <strong>Motor óptimo para tu hardware:</strong> ${esc(mp.nombre)} · <span class="badge badge-cyan">${esc(mp.formato_optimo)}</span>
           <div class="muted-text" style="margin-top:2px;">${esc(mp.motivo)} ${esc(motoresRec.recomendacion_moe || "")}</div>
         </div>`
      : "";
    tierBox.innerHTML = `
      <div class="row-between">
        <div>
          <strong>Perfil detectado: ${esc((tier.tier || "local").toUpperCase())}</strong>
          <p class="muted-text">${esc(tier.descripcion || "Hardware listo para inferencia 100% local.")}</p>
        </div>
        <span class="badge badge-emerald">Hardware verificado</span>
      </div>
      ${motorHtml}
    `;
  }

  function _renderGpuDriversPanel($, esc, gpu) {
    const badge = $("gpu-drivers-pref-badge");
    const body = $("gpu-drivers-diag-body");
    const btnAp = $("btn-gpu-prefs-apply");
    const btnRev = $("btn-gpu-prefs-revert");
    if (!body || !gpu) return;
    const drivers = Array.isArray(gpu.controladores) ? gpu.controladores : [];
    const exes = Array.isArray(gpu.ejecutables_gpu) ? gpu.ejecutables_gpu : [];
    const recs = Array.isArray(gpu.recomendaciones) ? gpu.recomendaciones : [];
    const okCount = exes.filter((e) => e.alto_rendimiento_activo).length;
    const pend = Number(gpu.pendientes_preferencia_alto_rendimiento || 0);
    if (badge) {
      if (!exes.length) {
        badge.className = "badge badge-muted";
        badge.textContent = "Sin binarios GPU";
      } else if (pend === 0) {
        badge.className = "badge badge-emerald";
        badge.textContent = `Alto rendimiento (${okCount}/${exes.length})`;
      } else {
        badge.className = "badge badge-amber";
        badge.textContent = `${pend} motor(es) pendientes`;
      }
    }
    if (btnAp) btnAp.disabled = !exes.length || pend === 0;
    if (btnRev) btnRev.disabled = okCount === 0;

    const drvHtml = drivers.length
      ? drivers
          .map((d) => {
            const ageBadge = d.desactualizado
              ? `<span class="badge badge-amber" style="margin-left:6px;">${Number(d.antiguedad_dias || 0)} días · actualizar</span>`
              : `<span class="badge badge-emerald" style="margin-left:6px;">Al día</span>`;
            return `<div style="margin-bottom:4px;"><strong>${esc(d.nombre)}</strong> · v<code>${esc(d.version || "--")}</code> (${esc(d.fecha_iso || d.fecha_raw || "--")})${ageBadge}</div>`;
          })
          .join("")
      : `<div>Sin controladores de pantalla detectados.</div>`;

    const recsHtml = recs.length
      ? `<ul style="margin:6px 0 0 16px;padding:0;">${recs
          .map(
            (r) =>
              `<li style="margin-bottom:4px;"><strong>${esc(r.titulo)}:</strong> ${esc(r.detalle)}${
                r.url_referencia
                  ? ` <a href="${esc(r.url_referencia)}" target="_blank" rel="noopener noreferrer">Driver oficial</a>`
                  : ""
              }</li>`
          )
          .join("")}</ul>`
      : `<div style="margin-top:4px;">Sin avisos pendientes para los controladores detectados.</div>`;

    body.innerHTML = `${drvHtml}<div>Motores con GPU Alto Rendimiento (<code>HKCU</code>): <strong>${okCount}/${exes.length}</strong></div>${recsHtml}`;
  }

  async function loadOsTuningStatus(ctx) {
    const { $, api, esc } = ctx;
    const openBtn = $("btn-open-os-tuning-modal");
    try {
      const ost = await api("/api/system/os-tuning");
      if (!ost || !ost.soportado) { openBtn?.classList.add("hidden"); return; }
      openBtn?.classList.remove("hidden");
      const badge = $("phase1-os-tuning-badge");
      const btnApply = $("btn-phase1-os-tuning-apply");
      const btnRev = $("btn-phase1-os-tuning-revert");
      const necesitaOpt = Boolean(ost.requiere_optimizacion !== undefined ? ost.requiere_optimizacion : ost.tdr_bajo_para_ia);
      if (necesitaOpt) {
        if (openBtn) {
          openBtn.className = "btn btn-primary btn-sm";
          openBtn.textContent = "Optimización SO";
          openBtn.title = "Opcional: optimiza Windows una sola vez (gráfica, antivirus y temperatura)";
        }
        if (badge) { badge.className = "badge badge-amber"; badge.textContent = ost.tdr_bajo_para_ia ? "Pendiente" : "Faltan perfiles térmicos"; }
        btnApply?.classList.remove("hidden");
        btnRev?.classList.add("hidden");
      } else {
        if (openBtn) {
          openBtn.className = "btn btn-outline btn-sm";
          openBtn.textContent = "Optimización SO ✓";
          openBtn.title = "Windows optimizado (puedes ver detalles, drivers GPU o revertir cuando quieras)";
        }
        if (badge) { badge.className = "badge badge-emerald"; badge.textContent = ost.planes_energia_configurados ? "Aplicada (Turbo/Frío activos)" : "Aplicada"; }
        btnApply?.classList.add("hidden");
        btnRev?.classList.remove("hidden");
      }
      try {
        const gpu = await api("/api/system/gpu-drivers");
        _renderGpuDriversPanel($, esc, gpu);
      } catch (errGpu) {
        const body = $("gpu-drivers-diag-body");
        if (body) body.textContent = `No se pudo leer diagnóstico GPU (${errGpu?.message || "error"}).`;
      }
    } catch (errOs) {
      console.debug("No se pudo cargar estado OS tuning:", errOs);
    }
  }

  function crear(ctx) {
    const { $, api, applyLocaleUI, esc, renderPhase3Tools, renderUpdatesBanner, state } = ctx;

    function updateStatusUI(status) {
      state.status = status;
      const hw = status.hardware || {};
      const tel = status.telemetria || {};
      const srv = status.servidor || {};
      const tier = status.tier || {};
      if ($("privacy-mode-label")) $("privacy-mode-label").textContent = (status.privacidad || {}).modo || "estandar";
      const bunkerCerrado = (status.bunker || { cerrado: true }).cerrado !== false;
      actualizarControlesBunker($, status, bunkerCerrado);
      renderUpdatesBanner(status.actualizaciones, bunkerCerrado);
      renderPhase3Tools();
      actualizarTelemetriaYMotor($, esc, srv, tel, hw);
      renderPhase1Hardware($, esc, hw, tel, tier, status.motores_recomendados);
      actualizarSelectorParejas($, esc, status, srv);
      if ($("hero-tier-badges")) {
        $("hero-tier-badges").innerHTML = [
          `<span class="badge badge-indigo">Nivel: ${esc((tier.tier || "local").toUpperCase())}</span>`,
          `<span class="badge badge-cyan">${esc(hw.nombre_gpu_principal || "CPU")}</span>`,
          `<span class="badge badge-emerald">${(hw.ram_total_gb ?? 0).toFixed(0)} GB RAM</span>`,
        ].join("");
      }
    }

    return {
      updateStatusUI,
      renderPhase1Hardware: (hw, tel, tier, motoresRec) => renderPhase1Hardware($, esc, hw, tel, tier, motoresRec),
      refreshStatus: async () => {
        const _setServerStoppedBanner = (mostrar) => {
          let banner = document.getElementById("guarida-server-stopped-banner");
          if (mostrar) {
            if (!banner) {
              banner = document.createElement("div");
              banner.id = "guarida-server-stopped-banner";
              banner.setAttribute("role", "alert");
              banner.style.cssText =
                "position:fixed;top:0;left:0;right:0;z-index:9999;padding:12px 18px;background:#7f1d1d;color:#fff;border-bottom:2px solid #f59e0b;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:13px;box-shadow:0 4px 18px rgba(0,0,0,0.45);";
              banner.innerHTML =
                `<div><strong>⚠ Motor y servidor de GuarIdA detenidos</strong> · Se ha parado por cierre automático por inactividad (30 min) o cierre de la consola lanzadora. Vuelve a arrancar GuarIdA (<code>.\\runtime\\python\\python.exe src\\main.py --web</code>) para continuar.</div>` +
                `<button type="button" class="btn btn-primary btn-xs" id="btn-reload-after-stop">Recargar conexión</button>`;
              document.body.prepend(banner);
              banner.querySelector("#btn-reload-after-stop")?.addEventListener("click", () => window.location.reload());
            }
            banner.classList.remove("hidden");
            const pill = $("server-status-pill");
            if (pill) {
              pill.className = "pill pill-offline";
              pill.innerHTML = `<span class="dot dot-rose"></span> Servidor detenido`;
            }
          } else if (banner) {
            banner.classList.add("hidden");
          }
        };
        try {
          const st = await api("/api/status");
          state._statusFailCount = 0;
          _setServerStoppedBanner(false);
          updateStatusUI(st);
          return st;
        } catch (err) {
          state._statusFailCount = Number(state._statusFailCount || 0) + 1;
          if (state._statusFailCount >= 2) {
            _setServerStoppedBanner(true);
          }
          throw err;
        }
      },
      loadOsTuningStatus: () => loadOsTuningStatus(ctx),
      loadLocaleConfig: async () => {
        const cfg = await api("/api/settings/locale");
        state.locale = cfg;
        if ($("locale-lang-select")) $("locale-lang-select").value = cfg.idioma || "es";
        if ($("locale-region-select")) $("locale-region-select").value = cfg.region_normativa || "ES_EU";
        if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa || "ES_EU";
        loadOsTuningStatus(ctx);
        if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion || "";
        applyLocaleUI(cfg.idioma || "es");
        return cfg;
      },
    };
  }

  global.GuarIdAEstadoUI = { crear };
})(window);
