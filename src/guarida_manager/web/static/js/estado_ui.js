/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Estado global de motor/bunker, hardware de Fase 1, tuning SO e idioma */

(function (global) {
  "use strict";

  function actualizarControlesBunker($, status, bunkerCerrado) {
    const topBunkerBtn = $("btn-bunker-toggle-top");
    if (topBunkerBtn) {
      topBunkerBtn.className = bunkerCerrado
        ? "pill pill-offline bunker-pill-btn"
        : "pill pill-bunker-open bunker-pill-btn";
      topBunkerBtn.title = bunkerCerrado
        ? "Búnker cerrado (100% offline por defecto). Clic para abrir en modo desarrollo."
        : "Búnker abierto (modo desarrollo/red activo). Clic para volver a cerrar.";
      topBunkerBtn.innerHTML = bunkerCerrado
        ? `<span class="dot dot-emerald"></span> <span id="bunker-top-label">Búnker cerrado</span>`
        : `<span class="dot dot-amber"></span> <span id="bunker-top-label">Búnker abierto</span>`;
    }
    const p7Badge = $("phase7-bunker-badge");
    if (p7Badge) {
      p7Badge.className = bunkerCerrado ? "badge badge-emerald" : "badge badge-amber";
      p7Badge.textContent = bunkerCerrado ? "Búnker cerrado · 100% Offline" : "Búnker abierto · Desarrollo / Red";
    }
    if ($("bunker-mode-label")) {
      $("bunker-mode-label").textContent = bunkerCerrado ? "Cerrado (Offline)" : "Abierto (Desarrollo)";
    }
    if ($("idle-shutdown-label")) {
      $("idle-shutdown-label").textContent =
        status.cierre_inactividad_activo !== false ? "Activo (30 min)" : "Desactivado (Siempre abierto)";
    }
    const chkWeb = $("chk-web-search");
    if (chkWeb) {
      chkWeb.disabled = bunkerCerrado;
      if (bunkerCerrado) chkWeb.checked = false;
      chkWeb.title = bunkerCerrado
        ? "No se puede consultar a internet mientras el Modo Búnker esté activo."
        : "Autorizar consulta a internet para obtener información actualizada";
    }
    const webPill = $("btn-web-auth-pill");
    if (webPill) {
      webPill.classList.toggle("hidden", bunkerCerrado);
      const activoWeb = !bunkerCerrado && Boolean(chkWeb?.checked);
      webPill.textContent = activoWeb ? "🌐 Web: ON" : "🌐 Web: OFF";
      webPill.classList.toggle("pill-active", activoWeb);
    }
    const discEl = $("composer-disclaimer");
    if (discEl) {
      discEl.textContent = bunkerCerrado
        ? "GuarIdA ejecuta tus modelos 100 % en local. Comprueba siempre las respuestas y referencias citadas. No se podrá consultar a internet mientras el búnker esté activo."
        : "GuarIdA ejecuta tus modelos 100 % en local. Comprueba siempre las respuestas y referencias citadas. Búnker abierto: puedes autorizar consultas a internet desde las opciones del chat o con /web.";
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

  async function loadOsTuningStatus(ctx) {
    const { $, api } = ctx;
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
          openBtn.title = "Windows optimizado (puedes ver detalles o revertir cuando quieras)";
        }
        if (badge) { badge.className = "badge badge-emerald"; badge.textContent = ost.planes_energia_configurados ? "Aplicada (Turbo/Frío activos)" : "Aplicada"; }
        btnApply?.classList.add("hidden");
        btnRev?.classList.remove("hidden");
      }
    } catch (_) {}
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
        const st = await api("/api/status");
        updateStatusUI(st);
        return st;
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
