/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Banners de progreso de calibracion, cancelacion de descargas y polling de Fase 2 */

(function (global) {
  "use strict";

  const PASOS_LABELS_MAP = {
    7: ["1. Recon.", "2. Temp.", "3. Muestreo", "4. Prompt", "5. Perfiles", "6. Hold-out", "7. Ficha"],
    6: ["0. Base", "1. GPU (ngl)", "2. Ctx", "3. Batch/FA", "4. KV Cache", "5. Flags"],
    4: ["1. Carga", "2. JSON", "3. Código AST", "4. Factual"],
    3: ["1. Barrido HW", "2. Tests Precisión", "3. Calibración CAM"],
  };

  function construirChipsCola(esc, trabajos) {
    return trabajos
      .map((t) => {
        if (t.estado === "ok") {
          const vel = t.tg_mediana ? ` · ${Number(t.tg_mediana).toFixed(1)} tok/s` : "";
          return `<span class="dl-queue-chip is-done">✓ ${esc(t.nombre || t.modelo_id)} (${Number(t.precision_pct ?? 0).toFixed(0)}%${vel})</span>`;
        }
        if (t.estado === "probando") {
          const etapaTxt = t.total_etapas && Number(t.total_etapas) > 1 ? ` · Fase ${t.etapa_actual}/${t.total_etapas}` : "";
          return `<span class="dl-queue-chip is-active">⚙ ${esc(t.nombre || t.modelo_id)}${esc(etapaTxt)} (${t.paso}/${t.total_pasos}) <button type="button" class="btn-cancel-queue-item" data-model="${esc(t.modelo_id || "")}" title="Cancelar esta tarea en curso" aria-label="Cancelar ${esc(t.nombre || t.modelo_id)}" style="background:none;border:none;color:inherit;cursor:pointer;padding:0 2px;font-weight:700;margin-left:4px;">&times;</button></span>`;
        }
        if (t.estado === "error") {
          return `<span class="dl-queue-chip is-error" title="${esc(t.error || "")}">✗ ${esc(t.nombre || t.modelo_id)} (error)</span>`;
        }
        return `<span class="dl-queue-chip is-queued">⏳ ${esc(t.nombre || t.modelo_id)} <button type="button" class="btn-cancel-queue-item" data-model="${esc(t.modelo_id || "")}" title="Quitar esta tarea de la cola" aria-label="Quitar ${esc(t.nombre || t.modelo_id)} de la cola" style="background:none;border:none;color:inherit;cursor:pointer;padding:0 2px;font-weight:700;margin-left:4px;">&times;</button></span>`;
      })
      .join("");
  }

  function construirPasosHtml(actual) {
    const pasoAct = Number(actual?.paso || 0);
    const totalPasos = Number(actual?.total_pasos || 4);
    const etapaAct = Number(actual?.etapa_actual || 0);
    const totalEtapas = Number(actual?.total_etapas || 0);
    const renderPills = (labels, activo) =>
      labels
        .map((lbl, i) => {
          const idx = i + 1;
          const cls = idx < activo ? "is-done" : idx === activo ? "is-active" : "";
          const ico = idx < activo ? "✓" : idx === activo ? "⚙" : "○";
          return `<span class="cal-step-pill ${cls}">${ico} ${lbl}</span>`;
        })
        .join("");
    const autoEtapasHtml =
      totalEtapas === 3
        ? `<div class="cal-steps-row" style="margin-bottom:4px;">${renderPills(["1. Barrido HW", "2. Precisión", "3. CAM"], etapaAct)}</div>`
        : "";
    const pasosLabels = PASOS_LABELS_MAP[totalPasos] || [];
    const subStepsHtml = pasosLabels.length
      ? `<div class="cal-steps-row">${renderPills(pasosLabels, pasoAct)}</div>`
      : "";
    const badgePasoTxt =
      totalEtapas === 3
        ? `Fase ${etapaAct}/3 · ${totalPasos === 7 ? "Sub-fase" : "Paso"} ${pasoAct}/${totalPasos}`
        : `${totalPasos === 7 ? "Sub-fase" : "Paso"} ${pasoAct}/${totalPasos}`;
    return { camStepsHtml: autoEtapasHtml + subStepsHtml, badgePasoTxt };
  }

  function construirHwStripHtml(tel) {
    if (!tel) return "";
    return `<div class="cal-hw-strip">
      <span>CPU: <strong>${Number(tel.cpu_pct ?? 0).toFixed(0)}%</strong></span>
      <span>RAM: <strong>${Number(tel.ram_usada_gb ?? 0).toFixed(1)}/${Number(tel.ram_total_gb ?? 0).toFixed(0)} GB</strong></span>
      <span>${tel.vram_total_gb > 0 ? `VRAM/GTT: <strong>${Number(tel.vram_usada_gb ?? 0).toFixed(1)}/${Number(tel.vram_total_gb).toFixed(0)} GB</strong>` : "GPU: <strong>CPU</strong>"}</span>
      <span>Temp: <strong>${tel.temperatura_c != null ? `${Number(tel.temperatura_c).toFixed(0)}°C` : "--"}</strong></span>
    </div>`;
  }

  function renderBannerEnContenedores(banners, html, wireDetails, extraFn) {
    banners.forEach((b) => {
      const prevHistScroll = b.querySelector(".hist-run-list")?.scrollTop || 0;
      b.innerHTML = html;
      b.classList.remove("hidden");
      const listEl = b.querySelector(".hist-run-list");
      if (listEl && prevHistScroll > 0) listEl.scrollTop = prevHistScroll;
      wireDetails(b);
      if (extraFn) extraFn(b);
    });
  }

  function actualizarResumenColaPorLog($, calData, state) {
    const el = $("queue-by-log-summary");
    if (!el) return;
    const trabajos = calData?.trabajos || [];
    const activosCal = trabajos.filter((t) => t.estado === "probando" || t.estado === "en_cola").length;
    const erroresCal = trabajos.filter((t) => t.estado === "error").length;
    const dlActivas = Number(state?.downloadsActiveCount || 0);
    const partes = [];
    if (dlActivas > 0) partes.push(`Descargas: ${dlActivas} activa(s)`);
    if (activosCal > 0) partes.push(`Afinamiento/Motor: ${activosCal} en curso/cola`);
    if (erroresCal > 0) partes.push(`Errores: ${erroresCal}`);
    el.textContent = partes.length
      ? `Actividad en vivo · ${partes.join(" · ")}`
      : "En reposo · Abre cualquier log en su propia ventana independiente sin afectar a GuarIdA.";
  }

  function renderCalibrationBanner(ctx, calData) {
    const {
      $, esc, explicarParametroPaso, formatEta,
      renderCalibrationHistoryHtml, renderTuningExtraGuideHtml,
      state, syncRightActivityState, wireCalibrationDetailsState,
    } = ctx;
    actualizarResumenColaPorLog($, calData, state);
    const banners = [$("phase4-calibration-banner")].filter(Boolean);
    if (!banners.length) return;
    const trabajos = calData?.trabajos || [];
    const historial = calData?.historial || [];
    const res = calData?.resumen || {};
    const hayErrores = !calData?.activa && (res.errores || 0) > 0;

    if (!calData || (!calData.activa && !hayErrores)) {
      if (historial.length > 0) {
        const histHtml = `
          <div class="row-between">
            <strong>Cola de Afinamiento (en reposo · ${historial.length} ejecución/es en histórico)</strong>
            <span class="badge badge-muted">Histórico disponible</span>
          </div>
          ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
          ${renderTuningExtraGuideHtml(state.calGuideOpen)}
        `;
        renderBannerEnContenedores(banners, histHtml, wireCalibrationDetailsState);
      } else {
        banners.forEach((b) => { b.classList.add("hidden"); b.innerHTML = ""; });
      }
      syncRightActivityState(undefined, 0);
      return;
    }

    const chipsHtml = construirChipsCola(esc, trabajos);
    if (!calData.activa && hayErrores) {
      const erroresList = trabajos
        .filter((t) => t.estado === "error")
        .map((t) => `<li><strong>${esc(t.nombre || t.modelo_id)}:</strong> ${esc(t.error || "Error")}</li>`)
        .join("");
      const errHtml = `
        <div class="row-between">
          <strong>Tests finalizados con ${res.errores} aviso(s) y ${res.completados} modelo(s) calibrado(s)</strong>
          <button class="btn btn-ghost btn-xs btn-close-cal-banner" type="button">Ocultar</button>
        </div>
        <ul style="margin:4px 0 6px 18px;font-size:12px;color:#fda4af;">${erroresList}</ul>
        <div class="dl-live-queue">${chipsHtml}</div>
        ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
        ${renderTuningExtraGuideHtml(state.calGuideOpen)}
      `;
      renderBannerEnContenedores(banners, errHtml, wireCalibrationDetailsState, (b) => {
        b.querySelector(".btn-close-cal-banner")?.addEventListener("click", () => {
          b.classList.add("hidden");
          syncRightActivityState(undefined, 0);
        });
      });
      syncRightActivityState(undefined, 0);
      return;
    }

    const actual = res.actual;
    const posActual = Math.min(res.total_modelos || trabajos.length, (res.completados || 0) + (res.errores || 0) + 1);
    const { camStepsHtml, badgePasoTxt } = construirPasosHtml(actual);
    const hintTxt = explicarParametroPaso(actual?.paso_texto);
    const eventos = calData?.eventos || [];
    const feedHtml = eventos.length
      ? `<div class="cal-live-feed">${eventos.slice(-7).map((ev) => `<div class="cal-live-feed-line">${esc(ev)}</div>`).join("")}</div>`
      : "";
    const pausaTermicaBadge = res.pausa_termica_activa
      ? `<span class="badge badge-amber" style="margin-left:6px;">⏸ Pausa térmica${res.pausa_termica_temp_c != null ? ` (${Number(res.pausa_termica_temp_c).toFixed(0)}°C)` : ""}</span>`
      : "";
    const pausaDescTxt = Number(res.pausa_termica_s || 0) >= 1
      ? ` · Pausa térmica: <strong>${esc(formatEta(res.pausa_termica_s))}</strong> (no puntúa)`
      : "";
    const finEstTxt = res.pausa_termica_activa ? "En pausa térmica" : res.hora_fin_est ? `~${res.hora_fin_est}` : "--:--:--";
    const calHtml = `
      <div class="dl-live-grid">
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Proceso actual (${posActual}/${res.total_modelos || 1}): ${esc(actual ? (actual.nombre || actual.modelo_id) : "...")}</strong>
            <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge badge-indigo">${esc(badgePasoTxt)}</span>${pausaTermicaBadge}
              <button class="btn btn-outline btn-xs btn-stop-cal" type="button" data-model="${esc(actual?.modelo_id || "")}" title="Detener la tarea de calibración o evaluación en curso">⏹ Parar tarea</button>
            </span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(5, Number(actual?.pct || 0)))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(actual?.paso_texto || "Preparando...")}</span>
            <span class="dl-live-eta">Restante: ${esc(formatEta(res.eta_actual_s))}</span>
          </div>
          ${hintTxt ? `<div class="cal-param-hint">${esc(hintTxt)}</div>` : ""}
          ${camStepsHtml}
        </div>
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Progreso de la cola · ${esc(res.pendientes === 1 ? "Queda 1 modelo" : `Quedan ${res.pendientes || 0} modelos`)}</strong>
            <span class="badge badge-cyan">${Number(res.pct_global || 0).toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(4, Number(res.pct_global || 0)))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>Inicio: <strong>${esc(res.inicio_hora || "--:--:--")}</strong> · Transcurrido: <strong>${esc(formatEta(res.transcurrido_s))}</strong>${pausaDescTxt}</span>
            <span class="dl-live-eta">Fin est.: <strong>${esc(finEstTxt)}</strong></span>
          </div>
          ${construirHwStripHtml(calData?.telemetria || state.status?.telemetria || null)}
        </div>
      </div>
      ${feedHtml}
      <div class="dl-live-queue">${chipsHtml}</div>
      ${renderTuningExtraGuideHtml(state.calGuideOpen)}
      ${renderCalibrationHistoryHtml(historial, state.calHistoryOpen, state.calHistoryRunOpen)}
    `;
    renderBannerEnContenedores(banners, calHtml, wireCalibrationDetailsState, (b) => {
      const feedEl = b.querySelector(".cal-live-feed");
      if (feedEl) feedEl.scrollTop = feedEl.scrollHeight;
      b.querySelectorAll(".btn-cancel-queue-item").forEach((btnItem) => {
        btnItem.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const mid = btnItem.getAttribute("data-model") || "";
          if (!mid) return;
          btnItem.disabled = true;
          btnItem.textContent = "…";
          try {
            const resp = await ctx.api("/api/calibration/cancel", {
              method: "POST",
              body: JSON.stringify({ modelo_id: mid }),
            });
            const msg = resp?.detencion_activa
              ? `Detención solicitada para '${mid}'.`
              : `Tarea '${mid}' quitada de la cola.`;
            ctx.showToast(msg, "info");
          } catch (err) {
            btnItem.disabled = false;
            btnItem.textContent = "×";
            ctx.showToast(err.message || "No se pudo cancelar la tarea", "error");
          }
        });
      });
      b.querySelector(".btn-stop-cal")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        const mid = btn.getAttribute("data-model") || "";
        btn.disabled = true;
        btn.textContent = "Parando...";
        try {
          await ctx.api("/api/calibration/cancel", {
            method: "POST",
            body: JSON.stringify(mid ? { modelo_id: mid } : {}),
          });
          ctx.showToast("Detención solicitada. La tarea actual se parará al finalizar el paso en curso.", "info");
        } catch (err) {
          btn.disabled = false;
          btn.textContent = "⏹ Parar tarea";
          ctx.showToast(err.message || "No se pudo detener la tarea", "error");
        }
      });
    });
    syncRightActivityState(undefined, Number(res.pendientes || trabajos.length || 1));
  }

  async function cancelarDescargaModelo(ctx, mid) {
    if (!mid) return;
    const { api, renderDownloadBanner, renderPhase3Embeddings, renderPhase3Models, showToast, state } = ctx;
    try {
      await api("/api/downloads/cancel", { method: "POST", body: JSON.stringify({ modelo_id: mid }) });
      showToast(`Descarga cancelada: ${mid}`, "info");
      const data = await api("/api/downloads/progress");
      const map = {};
      for (const t of data.trabajos || []) map[t.modelo_id] = t;
      state.downloadJobs = map;
      state.downloadSummary = data.resumen || null;
      renderDownloadBanner(data);
      renderPhase3Embeddings();
      renderPhase3Models();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function startCalibrationPolling(ctx) {
    const { $, api, loadBook, loadCatalog, refreshStatus, renderPhase4EmbeddingsGrid, renderPhase4TestsGrid, showToast, state } = ctx;
    if (state.calPollTimer) return;
    const allBtn = $("btn-calibrate-all-phase4");
    const embBtn = $("btn-calibrate-embeddings-phase4");
    const launchBtn = $("btn-launch-run-selected");
    if (allBtn) allBtn.disabled = true;
    if (embBtn) embBtn.disabled = true;
    if (launchBtn) launchBtn.disabled = true;
    const tick = async () => {
      try {
        const data = await api("/api/calibration/progress");
        const map = {};
        const sigParts = [];
        for (const t of data.trabajos || []) {
          map[t.modelo_id] = t;
          sigParts.push(`${t.modelo_id}:${t.estado}:${t.etapa_actual || 0}`);
        }
        const nuevaFirma = sigParts.sort().join("|");
        const cambioEstado = state._calGridSig !== nuevaFirma;
        state._calGridSig = nuevaFirma;
        state.calibrationJobs = map;
        // Solo actualiza el banner/cola en cada tick; NO recarga toda la pagina si no cambio el estado de ninguna tarea.
        renderCalibrationBanner(ctx, data);
        if (cambioEstado) {
          renderPhase4TestsGrid();
          renderPhase4EmbeddingsGrid();
        }
        if (!data.activa) {
          clearInterval(state.calPollTimer);
          state.calPollTimer = null;
          if (allBtn) allBtn.disabled = false;
          if (embBtn) embBtn.disabled = false;
          if (launchBtn) launchBtn.disabled = (state.selectedTestModels?.size || 0) === 0;
          await Promise.all([loadCatalog(), loadBook(false), refreshStatus()]);
          renderPhase4TestsGrid();
          renderPhase4EmbeddingsGrid();
          global.GuarIdAEvents?.bus?.emit?.("calibration:finished");
          const res = data.resumen || {};
          showToast(
            (res.errores || 0) > 0
              ? `Tests v2 terminados: ${res.completados || 0} OK, ${res.errores} con error (revisa el aviso).`
              : "Tests v2_estricta completados",
            (res.errores || 0) > 0 ? "info" : "ok"
          );
        }
      } catch (errPoll) {
        console.debug("[GuarIdA] Error en sondeo de calibración:", errPoll);
      }
    };
    tick();
    state.calPollTimer = setInterval(tick, 1200);
  }

  function crear(ctx) {
    return {
      renderCalibrationBanner: (calData) => renderCalibrationBanner(ctx, calData),
      cancelarDescargaModelo: (mid) => cancelarDescargaModelo(ctx, mid),
      startCalibrationPolling: () => startCalibrationPolling(ctx),
    };
  }

  global.GuarIdACalibracionUI = { crear };
})(window);
