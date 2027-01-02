/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Panel Lanzador de Pruebas por Seleccion (Fase 2 · v2_estricta): checkboxes de modelos + Auto v2 exclusivo o tests combinables. */
(function (global) {
  "use strict";

  function _getSelectedSet(state) {
    if (!state.selectedTestModels) state.selectedTestModels = new Set();
    return state.selectedTestModels;
  }

  function _getCustomMetrics(state) {
    if (!state.selectedSingleMetrics) state.selectedSingleMetrics = new Set();
    return state.selectedSingleMetrics;
  }

  function _esEmbeddingModelo(state, modeloId) {
    const m = (state.models || []).find((x) => x.id === modeloId);
    if (m && m.categoria === "embedding") return true;
    const low = String(modeloId || "").toLowerCase();
    return low.includes("embed") || low.includes("bge-") || low.includes("minilm");
  }

  function _modelosElegibles(state) {
    const isNoLlama = global.GuarIdAAfinamientoReglas?.esModeloNoLlama || (() => false);
    return (state.models || []).filter((m) => m.en_disco && !isNoLlama(m));
  }

  function _syncExclusividadAuto($) {
    const chkAuto = $("launch-opt-auto");
    const isAuto = Boolean(chkAuto?.checked);
    const otrosIds = [
      "launch-opt-llama",
      "launch-opt-score",
      "launch-opt-cam",
      "launch-opt-creativas",
      "launch-opt-esp-select",
      "btn-launch-add-metric",
    ];
    for (const id of otrosIds) {
      const el = $(id);
      if (!el) continue;
      el.disabled = isAuto;
      if (isAuto && el.type === "checkbox") el.checked = false;
    }
    const chipsBox = $("launch-selected-metrics-chips");
    if (chipsBox) chipsBox.style.opacity = isAuto ? "0.45" : "1";
  }

  function _renderMetricChips(ctx) {
    const { $, esc, state } = ctx;
    const box = $("launch-selected-metrics-chips");
    if (!box) return;
    const set = _getCustomMetrics(state);
    const isAuto = Boolean($("launch-opt-auto")?.checked);
    if (!set.size) {
      box.innerHTML = `<span class="muted-text" style="font-size:11.5px;">Ninguna métrica individual añadida.</span>`;
      return;
    }
    const labels = Object.fromEntries([
      ...(ctx.ESP_TILES || []),
      ...(ctx.ESP_CREATIVAS_TILES || global.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || []),
    ]);
    box.innerHTML = Array.from(set).map((id) =>
      `<span class="param-chip badge-indigo" style="display:inline-flex;align-items:center;gap:4px;">
        ${esc(labels[id] || id)}
        ${!isAuto ? `<button type="button" data-rm-launch-metric="${esc(id)}" style="background:none;border:none;color:inherit;cursor:pointer;font-weight:700;padding:0 2px;" aria-label="Quitar">&times;</button>` : ""}
      </span>`
    ).join("");
    box.querySelectorAll("[data-rm-launch-metric]").forEach((b) => {
      b.addEventListener("click", () => {
        set.delete(b.getAttribute("data-rm-launch-metric"));
        _renderMetricChips(ctx);
      });
    });
  }

  function _renderV2StatusBar(ctx, status) {
    const { $, esc } = ctx;
    const bar = $("phase2-v2-status-bar");
    if (!bar || !status) return;
    const c = status.conteos || {};
    const mig = status.migracion || {};
    const chk = status.check_actualizacion_llama || {};
    const badgeBin = chk.requiere_rebarrido_global || chk.requiere_rebarrido_modelos
      ? `<span class="badge badge-amber">⚠ llama-server actualizado: revisar barrido</span>`
      : chk.binario_detectado
        ? `<span class="badge badge-emerald">✓ llama-server vigente (${esc(chk.version_actual || "ok")})</span>`
        : `<span class="badge badge-muted">Sin llama-server local</span>`;
    const avisoMig = mig.migrado_desde_v1
      ? `<div style="margin-top:4px;font-size:11.5px;color:var(--text-muted);">${esc(mig.aviso_usuario || "")}</div>`
      : "";
    const avisoChk = chk.motivo
      ? `<div style="margin-top:3px;font-size:11.5px;color:var(--text-muted);">${esc(chk.motivo)}</div>`
      : "";
    bar.innerHTML = `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
      <span class="badge badge-indigo" title="Base de datos independiente que solo guarda resultados limpios y comparables de v2_estricta">Base limpia: evaluacion_v2.db</span>
      <span><strong>${Number(c.modelos_con_especialidades || 0)}</strong> modelos con pruebas v2 · <strong>${Number(c.modelos_con_cam || 0)}</strong> con temperatura CAM v2 · <strong>${Number(c.modelos_con_embeddings || 0)}</strong> Embeddings v2</span>
      ${badgeBin}
    </div>${avisoMig}${avisoChk}`;
  }

  async function cargarEstadoV2(ctx, modelosApi) {
    if (!modelosApi || typeof modelosApi.getV2Status !== "function") return;
    try {
      const st = await modelosApi.getV2Status();
      if (st && st.ok) {
        ctx.state.v2Status = st;
        _renderV2StatusBar(ctx, st);
      }
    } catch (err) {
      const bar = ctx.$("phase2-v2-status-bar");
      if (bar) {
        bar.textContent = `No se pudo leer el estado de evaluacion_v2.db (${err?.message || "sin conexión"}).`;
      }
    }
  }

  function actualizarContadorSeleccion(ctx) {
    const { $, state } = ctx;
    const sel = _getSelectedSet(state);
    const badge = $("launch-selected-count");
    if (badge) badge.textContent = `${sel.size} seleccionado(s)`;
    const btnRun = $("btn-launch-run-selected");
    if (btnRun) {
      btnRun.disabled = sel.size === 0;
      btnRun.textContent = sel.size > 0 ? `▶ Lanzar tests v2 (${sel.size} modelo/s)` : "▶ Selecciona modelos primero";
    }
  }

  async function ejecutarPlanParaModelos(ctx, modelosApi, bus, modelosIds, plan) {
    const { $, state, showToast } = ctx;
    const ids = (modelosIds || []).filter(Boolean);
    if (!ids.length) {
      showToast("Selecciona al menos 1 modelo con los checkboxes antes de lanzar pruebas.", "info");
      return;
    }
    const modoEjecucion = $("launch-v2-mode")?.value || "escalera_adaptativa";
    const perfilHw = $("launch-hw-profile")?.value || "estandar";
    const objetivoHw = $("launch-hw-objective")?.value || "equilibrado";

    if (plan.auto) {
      for (const mid of ids) {
        await modelosApi.runV2Auto(mid, {
          modo_ejecucion: modoEjecucion,
          incluir_barrido_hw: true,
          perfil_barrido: perfilHw,
          objetivo_scoring: objetivoHw,
          async: true,
        });
      }
      showToast(`Auto v2 (${modoEjecucion} · HW ${perfilHw}) encolado para ${ids.length} modelo(s).`, "ok");
      bus.emit("calibration:poll");
      return;
    }

    const totalTipos =
      (plan.llama ? 1 : 0) +
      (plan.score ? 1 : 0) +
      (plan.cam ? 1 : 0) +
      (plan.creativas ? 1 : 0) +
      (plan.especialidades?.length ? 1 : 0);
    if (!totalTipos) {
      showToast("Marca al menos un test (Auto v2, Barrido HW, 16 Técnicas, CAM v2, 10 Creativas o métricas individuales).", "info");
      return;
    }

    for (const mid of ids) {
      const esEmb = _esEmbeddingModelo(state, mid);
      // Orden lógico v2: 1) Barrido HW -> 2) CAM v2 (3 regímenes) -> 3) 16 Técnicas / Emb -> 4) 10 Creativas -> métricas individuales
      if (plan.llama) {
        await modelosApi.sweepModel(mid, { perfil: perfilHw, objetivo_scoring: objetivoHw, async: true });
      }
      if (plan.cam && !esEmb) {
        await modelosApi.runV2Cam(mid, { async: true });
      }
      if (plan.score) {
        if (esEmb) {
          await modelosApi.runV2Embedding(mid, { async: true });
        } else {
          await modelosApi.runV2Specialties(mid, {
            grupo: "tecnicas",
            modo_ejecucion: modoEjecucion,
            async: true,
          });
        }
      }
      if (plan.creativas && !esEmb) {
        await modelosApi.runV2Specialties(mid, {
          grupo: "creativas",
          modo_ejecucion: modoEjecucion,
          async: true,
        });
      }
      if (plan.especialidades?.length && !esEmb) {
        await modelosApi.runV2Specialties(mid, {
          especialidades: plan.especialidades,
          modo_ejecucion: modoEjecucion,
          async: true,
        });
      }
    }
    showToast(`Plan v2 (${modoEjecucion}) encolado para ${ids.length} modelo(s).`, "ok");
    bus.emit("calibration:poll");
  }

  function wireLanzadorSeleccion(ctx, modelosApi, bus, reRender) {
    const { $, esc, state } = ctx;
    const panel = $("phase2-selective-launcher");
    if (!panel) return;

    const selMetric = $("launch-opt-esp-select");
    if (selMetric && selMetric.options.length <= 1) {
      const allEsp = [
        ...(ctx.ESP_TILES || []),
        ...(ctx.ESP_CREATIVAS_TILES || global.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || []),
      ];
      selMetric.innerHTML = `<option value="">Añadir métrica individual...</option>` +
        allEsp.map(([id, lbl]) => `<option value="${esc(id)}">${esc(lbl)}</option>`).join("");
    }

    actualizarContadorSeleccion(ctx);
    _renderMetricChips(ctx);
    _syncExclusividadAuto($);
    if (state.v2Status) {
      _renderV2StatusBar(ctx, state.v2Status);
    } else if (!panel._v2StatusFetched) {
      panel._v2StatusFetched = true;
      void cargarEstadoV2(ctx, modelosApi);
    }

    if (panel._wired) return;
    panel._wired = true;

    $("launch-opt-auto")?.addEventListener("change", () => {
      if ($("launch-opt-auto")?.checked) {
        _getCustomMetrics(state).clear();
      }
      _syncExclusividadAuto($);
      _renderMetricChips(ctx);
    });

    $("btn-launch-add-metric")?.addEventListener("click", () => {
      const val = $("launch-opt-esp-select")?.value || "";
      if (!val || $("launch-opt-auto")?.checked) return;
      _getCustomMetrics(state).add(val);
      if ($("launch-opt-esp-select")) $("launch-opt-esp-select").value = "";
      _renderMetricChips(ctx);
    });

    $("btn-launch-sel-all")?.addEventListener("click", () => {
      const sel = _getSelectedSet(state);
      for (const m of _modelosElegibles(state)) sel.add(m.id);
      actualizarContadorSeleccion(ctx);
      reRender();
    });

    $("btn-launch-sel-pending")?.addEventListener("click", () => {
      const sel = _getSelectedSet(state);
      sel.clear();
      for (const m of _modelosElegibles(state)) {
        const v2 = m.evaluacion_v2 || null;
        const completoV2 = m.categoria === "embedding"
          ? Boolean(v2?.embedding)
          : Boolean(v2 && v2.cam && Number(v2.total_especialidades_v2 || 0) >= 16);
        if (!completoV2) sel.add(m.id);
      }
      actualizarContadorSeleccion(ctx);
      reRender();
    });

    $("btn-launch-sel-none")?.addEventListener("click", () => {
      _getSelectedSet(state).clear();
      actualizarContadorSeleccion(ctx);
      reRender();
    });

    $("btn-launch-run-selected")?.addEventListener("click", async () => {
      const ids = Array.from(_getSelectedSet(state));
      const plan = {
        auto: Boolean($("launch-opt-auto")?.checked),
        llama: Boolean($("launch-opt-llama")?.checked),
        score: Boolean($("launch-opt-score")?.checked),
        cam: Boolean($("launch-opt-cam")?.checked),
        creativas: Boolean($("launch-opt-creativas")?.checked),
        especialidades: Array.from(_getCustomMetrics(state)),
      };
      try {
        await ejecutarPlanParaModelos(ctx, modelosApi, bus, ids, plan);
      } catch (err) {
        ctx.showToast?.(`Error lanzando pruebas v2: ${err?.message || err}`, "error");
      }
    });

    if (bus && typeof bus.on === "function") {
      bus.on("calibration:finished", () => {
        void cargarEstadoV2(ctx, modelosApi);
      });
    }
  }

  global.GuarIdALanzador = {
    wireLanzadorSeleccion,
    actualizarContadorSeleccion,
    ejecutarPlanParaModelos,
    cargarEstadoV2,
  };
})(window);
