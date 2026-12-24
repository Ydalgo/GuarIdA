/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Cola de descargas, tarjetas de modelos/embeddings y polling de Fase 1/3 */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      api,
      completePhase,
      esc,
      formatSizeMb,
      getPendingSelectedModels,
      getRecommendationInfo,
      loadBook,
      loadCatalog,
      loadTools,
      refreshStatus,
      renderCompliancePill,
      showToast,
      state,
      syncRightActivityState,
    } = ctx;

  function formatEta(sec) {
    if (sec == null || !Number.isFinite(Number(sec))) return "calculando...";
    const s = Math.max(0, Math.round(Number(sec)));
    if (s < 1) return "< 1s";
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    const remS = s % 60;
    if (m < 60) return `${m}m ${remS}s`;
    const h = Math.floor(m / 60);
    const remM = m % 60;
    return `${h}h ${remM}m`;
  }

  function renderDownloadBanner(progressData) {
    const banner = $("global-download-banner");
    if (!banner) return;
    if (!progressData || !progressData.activas) {
      banner.classList.add("hidden");
      banner.innerHTML = "";
      syncRightActivityState(0);
      return;
    }

    const res = progressData.resumen || {};
    const actual = res.actual;
    const trabajos = progressData.trabajos || [];
    const posActual = Math.min(res.total_trabajos || trabajos.length, (res.completadas || 0) + 1);

    const actualPct = actual ? Number(actual.pct || 0) : 0;
    const actualSizeTxt = actual && actual.tamano_total_mb > 0
      ? `${formatSizeMb(actual.descargado_mb)} / ${formatSizeMb(actual.tamano_total_mb)}`
      : actual && actual.descargado_mb > 0
        ? `${formatSizeMb(actual.descargado_mb)}`
        : "Preparando...";
    const velTxt = actual && actual.velocidad_mb_s > 0
      ? `${Number(actual.velocidad_mb_s).toFixed(1)} MB/s`
      : "-- MB/s";
    const etaActualTxt = actual ? formatEta(actual.eta_segundos) : "calculando...";

    const globalPct = Number(res.pct_global || 0);
    const totalSizeTxt = res.total_mb > 0
      ? `${formatSizeMb(res.descargado_mb)} / ${formatSizeMb(res.total_mb)}`
      : `${res.completadas || 0}/${res.total_trabajos || trabajos.length} descargas`;
    const pendientesTxt = res.pendientes === 1
      ? "Queda 1 descarga"
      : `Quedan ${res.pendientes || 0} descargas`;
    const etaTotalTxt = formatEta(res.eta_total_s);

    const chipsHtml = trabajos
      .map((t) => {
        if (t.estado === "ok") {
          return `<span class="dl-queue-chip is-done">✓ ${esc(t.nombre || t.modelo_id)}</span>`;
        }
        if (t.estado === "descargando") {
          return `<span class="dl-queue-chip is-active">⬇ ${esc(t.nombre || t.modelo_id)} (${Number(t.pct || 0).toFixed(0)}%) <button type="button" class="dl-chip-cancel" data-cancel-id="${esc(t.modelo_id)}" title="Cancelar descarga">✕</button></span>`;
        }
        if (t.estado === "cancelado") {
          return `<span class="dl-queue-chip is-cancelled">✕ ${esc(t.nombre || t.modelo_id)} (cancelado)</span>`;
        }
        if (t.estado === "error") {
          return `<span class="dl-queue-chip is-error">✗ ${esc(t.nombre || t.modelo_id)}</span>`;
        }
        return `<span class="dl-queue-chip is-queued">⏳ ${esc(t.nombre || t.modelo_id)} <button type="button" class="dl-chip-cancel" data-cancel-id="${esc(t.modelo_id)}" title="Cancelar de la cola">✕</button></span>`;
      })
      .join("");

    banner.innerHTML = `
      <div class="dl-live-grid">
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Descarga actual (${posActual}/${res.total_trabajos || 1}): ${esc(actual ? (actual.nombre || actual.modelo_id) : "...")}</strong>
            <span class="badge badge-indigo">${actualPct.toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, actualPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(actualSizeTxt)} · ${esc(velTxt)}</span>
            <span class="dl-live-eta">Restante: ${esc(etaActualTxt)}</span>
          </div>
          <div class="muted-text">${esc(actual?.mensaje || "Conectando...")}</div>
        </div>
        <div class="dl-live-col">
          <div class="dl-live-head">
            <strong>Cola total · ${esc(pendientesTxt)}</strong>
            <span class="badge badge-cyan">${globalPct.toFixed(0)}%</span>
          </div>
          <div class="dl-progress-track dl-progress-track-lg">
            <div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, globalPct))}%"></div>
          </div>
          <div class="dl-live-stats">
            <span>${esc(totalSizeTxt)} · ${res.completadas || 0}/${res.total_trabajos || 0} completadas</span>
            <span class="dl-live-eta">Total restante: ${esc(etaTotalTxt)}</span>
          </div>
          <div class="muted-text">${res.en_cola ? `${res.en_cola} esperando en cola` : "Última descarga en curso"}</div>
        </div>
      </div>
      <div class="dl-live-queue">${chipsHtml}</div>
    `;
    banner.querySelectorAll("[data-cancel-id]").forEach((cbtn) => {
      cbtn.addEventListener("click", () => cancelarDescargaModelo(cbtn.getAttribute("data-cancel-id")));
    });
    banner.classList.remove("hidden");
    syncRightActivityState(Number(res.pendientes || trabajos.length || 1));
  }

  async function cancelarDescargaModelo(mid) {
    if (!mid) return;
    try {
      await api("/api/downloads/cancel", {
        method: "POST",
        body: JSON.stringify({ modelo_id: mid }),
      });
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

  function renderDownloadCard(m) {
    const job = state.downloadJobs[m.id];
    const downloading = job && job.estado === "descargando";
    const queued = job && job.estado === "en_cola";
    const busy = downloading || queued;
    const star = state.selectedRecModels.has(m.id) ? "★ " : "";
    const recInfo = getRecommendationInfo(m.id);
    const recBadge = recInfo ? recInfo.badge : "";
    const compPill = renderCompliancePill(m.cumplimiento);
    const estadoBadge = m.en_disco
      ? `<span class="badge badge-emerald">En disco (${m.tamano_mb || "?"} MB)</span>`
      : downloading
        ? `<span class="badge badge-indigo">Descargando ${Number(job.pct || 0).toFixed(0)}%</span>`
        : queued
          ? `<span class="badge badge-cyan">En cola</span>`
          : m.descartado
            ? `<span class="badge badge-amber" title="${esc(m.motivo_descarte || "Descartado previamente")}">Descartado</span>`
            : `<span class="badge badge-muted">Pendiente</span>`;
    const detailLine = downloading
      ? [
          job.tamano_total_mb > 0
            ? `${formatSizeMb(job.descargado_mb)} / ${formatSizeMb(job.tamano_total_mb)}`
            : null,
          job.velocidad_mb_s > 0 ? `${Number(job.velocidad_mb_s).toFixed(1)} MB/s` : null,
          `Quedan ~${formatEta(job.eta_segundos)}`,
        ]
          .filter(Boolean)
          .join(" · ")
      : "";
    const progressHtml = downloading
      ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(3, job.pct || 0))}%"></div></div>
         <div class="muted-text">${esc(detailLine || job.mensaje || "Descargando...")}</div>`
      : queued
        ? `<div class="muted-text">En cola esperando su turno...</div>`
        : job && job.estado === "error"
          ? `<div class="muted-text" style="color:#fda4af;">Error: ${esc(job.mensaje || "")}</div>`
          : m.descartado
            ? `<div class="muted-text" style="color:#b45309;">Ya probado y descartado${m.motivo_descarte ? `: ${esc(m.motivo_descarte)}` : ""}</div>`
            : "";
    const btn = busy
      ? `<button class="btn btn-danger btn-xs btn-cancel-dl-tab" data-cancel-id="${esc(m.id)}" type="button">✕ Cancelar</button>`
      : m.en_disco
        ? `<button class="btn btn-ghost btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Verificar</button>`
        : m.descartado
          ? `<button class="btn btn-outline btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Redescargar</button>`
          : `<button class="btn btn-primary btn-xs btn-dl-model-tab" data-model="${esc(m.id)}" type="button">Descargar</button>`;
    return `
      <div class="dl-card">
        <div class="dl-card-head">
          <div>
            <strong>${star}${esc(m.nombre_legible)}</strong>
            <div class="muted-text">${esc(m.id)} · ${Number(m.tamano_gb).toFixed(2)} GB</div>
          </div>
          ${estadoBadge}
        </div>
        <div class="dl-card-meta">${recBadge}${compPill}<span class="badge">${esc(m.categoria || "general")}</span><span class="badge ${m.formato && m.formato !== "gguf" ? "badge-cyan" : "badge-muted"}">${esc((m.formato || "gguf").toUpperCase())}</span></div>
        ${progressHtml}
        <div class="row-between">
          <span class="muted-text">${esc(m.idiomas_destacados || "")}</span>
          ${btn}
        </div>
      </div>
    `;
  }

  function wireDownloadCardButtons(container) {
    container.querySelectorAll(".btn-cancel-dl-tab").forEach((cbtn) => {
      cbtn.addEventListener("click", () => cancelarDescargaModelo(cbtn.getAttribute("data-cancel-id")));
    });
    container.querySelectorAll(".btn-dl-model-tab").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando descarga de '${mid}'...`, "info");
        try {
          await api("/api/models/download", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, async: true }),
          });
          startDownloadPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

  function renderPhase3Embeddings() {
    const grid = $("phase3-embeddings-grid");
    if (!grid) return;
    const embs = state.models.filter((m) => m.categoria === "embedding");
    grid.innerHTML = embs.map(renderDownloadCard).join("");
    wireDownloadCardButtons(grid);
  }

  function renderPhase3Models() {
    const grid = $("phase3-models-grid");
    if (!grid) return;
    const f = state.downloadsModelFilter;
    const domFiltro = ($("phase3-domain-select")?.value || "").trim().toLowerCase();
    const soloTools = Boolean($("chk-filter-tools")?.checked);
    const soloVision = Boolean($("chk-filter-vision")?.checked);
    const soloEns = Boolean($("chk-filter-ens")?.checked);
    const soloEuAiAct = Boolean($("chk-filter-eu-ai-act")?.checked);
    const mostrarIncompatibles = Boolean($("chk-show-incompatible-models")?.checked);
    const ocultadosHw = state.models.filter(
      (m) => m.categoria !== "embedding" && m.viable_hardware === false && !m.en_disco
    ).length;
    const lblIncomp = $("lbl-show-incompatible-models");
    if (lblIncomp) {
      lblIncomp.textContent = ocultadosHw > 0
        ? `Mostrar también modelos incompatibles con este hardware (${ocultadosHw} oculto(s))`
        : "Mostrar también modelos incompatibles con este hardware";
    }
    const filtrados = state.models.filter((m) => {
      if (m.categoria === "embedding") return false;
      if (!mostrarIncompatibles && m.viable_hardware === false && !m.en_disco) return false;
      if (state.msdaFilteredIds && !state.msdaFilteredIds.has(m.id)) return false;
      if (domFiltro && String(m.dominio || "general").toLowerCase() !== domFiltro) return false;
      if (soloTools && !m.soporta_tools) return false;
      if (soloVision && !m.soporta_vision && m.categoria !== "vision") return false;
      if (soloEns && !m.apto_ens) return false;
      if (soloEuAiAct && !m.apto_eu_ai_act) return false;
      if (f === "all") return true;
      if (f === "recommended") {
        const r = getRecommendationInfo(m.id);
        return r?.tier === "recomendado" || r?.tier === "por_debajo";
      }
      if (f === "selected") return state.selectedRecModels.has(m.id);
      if (f === "local") return m.en_disco;
      if (f === "microchat") {
        return m.categoria === "microchat" || ((m.categoria === "chat" || m.categoria === "coder") && Number(m.tamano_gb || 0) <= 1.2);
      }
      if (f === "especialistas") {
        const dom = String(m.dominio || "").toLowerCase();
        return ["reasoning", "clinico", "especialista"].includes(m.categoria) || (dom !== "" && dom !== "general");
      }
      if (f === "weights") {
        return Boolean(m.formato && m.formato !== "gguf");
      }
      return m.categoria === f;
    });
    filtrados.sort((a, b) => {
      const aSel = state.selectedRecModels.has(a.id) ? 0 : 1;
      const bSel = state.selectedRecModels.has(b.id) ? 0 : 1;
      if (aSel !== bSel) return aSel - bSel;
      const rankRec = (id) => {
        const r = getRecommendationInfo(id);
        return r?.tier === "recomendado" ? 0 : r?.tier === "por_debajo" ? 1 : 2;
      };
      return rankRec(a.id) - rankRec(b.id);
    });
    grid.innerHTML = filtrados.length
      ? filtrados.map(renderDownloadCard).join("")
      : `<div class="muted-text">No hay modelos en este filtro.</div>`;
    wireDownloadCardButtons(grid);

    const dlSelBtn = $("btn-download-selected-models");
    if (dlSelBtn) {
      const pendingSel = getPendingSelectedModels();
      dlSelBtn.disabled = pendingSel.length === 0;
      dlSelBtn.textContent = pendingSel.length
        ? `Descargar seleccionados ★ (${pendingSel.length})`
        : "Seleccionados ya en disco ✓";
    }
  }

  function startDownloadPolling() {
    if (state.dlPollTimer) return;
    let pollErrors = 0;
    const tick = async () => {
      try {
        const data = await api("/api/downloads/progress");
        pollErrors = 0;
        const map = {};
        for (const t of data.trabajos || []) {
          map[t.modelo_id] = t;
        }
        state.downloadJobs = map;
        state.downloadSummary = data.resumen || null;
        renderDownloadBanner(data);
        renderPhase3Embeddings();
        renderPhase3Models();
        if (!data.activas) {
          clearInterval(state.dlPollTimer);
          state.dlPollTimer = null;
          renderDownloadBanner(null);
          await Promise.allSettled([loadCatalog(), loadTools(), loadBook(false), refreshStatus()]);
          const errores = (data.trabajos || []).filter((t) => t.estado === "error");
          if (state.autoAdvancePhase3) {
            state.autoAdvancePhase3 = false;
            if (errores.length) {
              showToast(
                `Error descargando '${errores[0].modelo_id}': ${errores[0].mensaje || "fallo de red"}`,
                "err"
              );
            } else {
              await completePhase(1);
            }
            return;
          }
          if (errores.length) {
            showToast(
              `Descarga finalizada con ${errores.length} error(es): ${errores[0].modelo_id}`,
              "err"
            );
          } else {
            showToast("Descarga finalizada", "ok");
          }
        }
      } catch (err) {
        pollErrors += 1;
        console.warn("[GuarIdA] Error consultando progreso de descargas:", err);
        if (pollErrors === 3) {
          showToast("No se pudo actualizar el progreso de descargas. Comprueba el servidor local.", "err");
        }
      }
    };
    tick();
    state.dlPollTimer = setInterval(tick, 1500);
  }

    return {
      formatEta,
      renderDownloadBanner,
      cancelarDescargaModelo,
      renderDownloadCard,
      wireDownloadCardButtons,
      renderPhase3Embeddings,
      renderPhase3Models,
      startDownloadPolling,
    };
  }

  global.GuarIdADescargasUI = { crear };
})(window);
