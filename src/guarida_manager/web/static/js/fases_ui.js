/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI del libro secuencial de 5 fases, cumplimiento, recomendaciones y catalogo. */

(function (global) {
  "use strict";

  function getPendingSelectedModels(state) {
    if (!state.selectedRecModels.size) return [];
    const enDisco = new Set(state.models.filter((m) => m.en_disco).map((m) => m.id));
    return Array.from(state.selectedRecModels).filter((id) => !enDisco.has(id));
  }

  function renderCompliancePill(esc, cump) {
    if (!cump) return "";
    if (cump.es_sin_censura) {
      return `<span class="compliance-pill comp-unc" title="${esc(cump.resumen_legal || "")}">Sin censura · I+D Privado</span>`;
    }
    if (cump.estado === "CONFORME") {
      const regLabel = cump.region === "UK" ? "UK" : cump.region === "GLOBAL" ? "EE.UU./Global" : "EU AI Act";
      return `<span class="compliance-pill comp-ok" title="${esc(cump.resumen_legal || "")}">&#10003; Conforme ${esc(regLabel)}</span>`;
    }
    return `<span class="compliance-pill comp-warn" title="${esc(cump.resumen_legal || "")}">&#9888; Revisión (${esc(cump.licencia || "?")})</span>`;
  }

  function getRecommendationInfo(state, modelId) {
    const rec = state.recommendations || {};
    const hitRec = (rec.recomendado || []).find((r) => r.id === modelId);
    if (hitRec) {
      return {
        tier: "recomendado",
        item: hitRec,
        badge: `<span class="badge badge-emerald" title="Recomendado para tu hardware (~${Number(hitRec.tok_s_estimado || 0).toFixed(0)} tok/s)">★ Recomendado</span>`,
      };
    }
    const hitBajo = (rec.por_debajo || []).find((r) => r.id === modelId);
    if (hitBajo) {
      return {
        tier: "por_debajo",
        item: hitBajo,
        badge: `<span class="badge badge-cyan" title="Por debajo del límite: muy rápido en tu equipo (~${Number(hitBajo.tok_s_estimado || 0).toFixed(0)} tok/s)">⚡ Ligero</span>`,
      };
    }
    const hitEncima = (rec.por_encima || []).find((r) => r.id === modelId);
    if (hitEncima) {
      return {
        tier: "por_encima",
        item: hitEncima,
        badge: `<span class="badge badge-amber" title="Por encima del límite de tu hardware">⛰ Exigente</span>`,
      };
    }
    return null;
  }

  function renderBookRail(ctx, openPhase) {
    const { $, esc, state, updateConfigToggleButton } = ctx;
    if (!state.book) return;
    const fases = state.book.fases || [];
    const doneVisibles = fases.filter((f) => f.completada).length;
    $("book-progress-count").textContent = `${doneVisibles}/${fases.length || 5}`;

    const segs = $("topbar-progress-segments");
    if (segs) {
      segs.innerHTML = fases
        .map((f, idx) => {
          const cls = f.completada ? "done" : f.num === state.currentPhase ? "current" : "";
          return `<span class="progress-seg ${cls}" title="Fase ${idx + 1}: ${esc(f.titulo)}"></span>`;
        })
        .join("");
    }

    const list = $("book-phases-list");
    if (!list) return;
    list.innerHTML = fases
      .map((f, idx) => {
        const pasoNum = idx + 1;
        const clsList = ["book-phase-item"];
        if (f.completada) clsList.push("done");
        else if (f.desbloqueada) clsList.push("current");
        else clsList.push("locked");
        if (f.num === state.currentPhase) clsList.push("active");
        const icon = f.completada ? "&#10003;" : f.desbloqueada ? String(pasoNum) : "&#128274;";
        const sub = f.completada ? f.resumen : f.desbloqueada ? (f.resumen_vivo || "Pendiente") : "Bloqueada";
        return `
          <button type="button" class="${clsList.join(" ")}" data-phase-nav="${f.num}">
            <span class="book-phase-top">
              <span class="book-phase-icon">${icon}</span>
              <span>${pasoNum}. ${esc(f.titulo)}</span>
            </span>
            <span class="book-phase-sub">${esc(sub)}</span>
          </button>
        `;
      })
      .join("");

    global.GuarIdAActions.delegateActions(list, {}, {
      key: "book-phases-list",
      attr: "data-phase-nav",
      autoDisable: false,
      defaultHandler: (btn) => openPhase(Number(btn.getAttribute("data-phase-nav")), false),
    });

    const curIdx = fases.findIndex((f) => f.num === state.currentPhase);
    const curObj = curIdx >= 0 ? fases[curIdx] : null;
    if (curObj && $("topbar-phase-pill")) {
      $("topbar-phase-pill").textContent = `Fase ${curIdx + 1} de ${fases.length} · ${curObj.titulo}`;
    }

    fases.forEach((f, idx) => {
      const kicker = document.querySelector(`.phase-page[data-phase="${f.num}"] .phase-kicker`);
      if (kicker) kicker.textContent = `PÁGINA ${idx + 1} DE ${fases.length}`;
      const nextBtn = document.querySelector(`[data-complete-phase="${f.num}"]`);
      if (!nextBtn) return;
      if (f.num === 1) {
        const pendingSel = getPendingSelectedModels(state);
        if (pendingSel.length > 0) {
          nextBtn.disabled = false;
          nextBtn.textContent = `Descargar seleccionados (${pendingSel.length}) y pasar a Afinamiento →`;
          nextBtn.title = "Descargará automáticamente los modelos que seleccionaste.";
          return;
        }
        nextBtn.textContent = "Completar Fase 1 y pasar a Afinamiento →";
      }
      nextBtn.disabled = !f.requisitos_ok;
      nextBtn.title = f.requisitos_ok ? "" : f.motivo_bloqueo || "Faltan requisitos";
    });
    updateConfigToggleButton();
  }

  function switchPhase4SubTab(ctx, tab) {
    const { $, loadProjectFilesAndAst, renderAstEmptyProjectState, renderAstProjectsSelect, state } = ctx;
    const isIde = tab === "ide";
    $("phase4-panel-chat")?.classList.toggle("hidden", isIde);
    $("phase4-panel-ide")?.classList.toggle("hidden", !isIde);
    $("btn-phase4-tab-chat")?.classList.toggle("btn-primary", !isIde);
    $("btn-phase4-tab-chat")?.classList.toggle("btn-outline", isIde);
    $("btn-phase4-tab-ide")?.classList.toggle("btn-primary", isIde);
    $("btn-phase4-tab-ide")?.classList.toggle("btn-outline", !isIde);
    if (isIde) {
      renderAstProjectsSelect();
      if (state.activeProjectId) loadProjectFilesAndAst(state.activeProjectId);
      else renderAstEmptyProjectState();
    }
  }

  function crear(ctx) {
    const {
      $, api, esc, renderPhase3Embeddings, renderPhase3Models, renderPhase3Tools,
      renderPhase4EmbeddingsGrid, renderPhase4TestsGrid, renderPhase6ArchiveTable,
      setPhasesRailVisible, showToast, state, updateConfigToggleButton,
    } = ctx;
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;

    async function loadRecommendations(objetivo = null) {
      const obj = objetivo || state.fineTuning?.objetivo_uso || "equilibrado";
      const data = await modelosApi.getRecommendations(obj);
      state.recommendations = data;
      if (Array.isArray(state.fineTuning?.modelos_preseleccionados)) {
        state.selectedRecModels = new Set(state.fineTuning.modelos_preseleccionados);
      }
      $("phase3-goal-group")?.querySelectorAll("[data-goal]").forEach((btn) => {
        btn.classList.toggle("active", btn.getAttribute("data-goal") === obj);
      });
      if ($("phase3-hw-rec-banner")) {
        const recNames = (data.recomendado || []).slice(0, 3).map((r) => esc(r.nombre_legible)).join(", ");
        $("phase3-hw-rec-banner").innerHTML = `<strong>★ Recomendado para tu equipo</strong> (${esc(data.hardware_resumen || "")} · ${esc(data.normativa_descripcion || "")}): ${recNames || "consulta las tarjetas marcadas"}`;
      }
      renderPhase3Models();
    }

    function renderCatalogPanelsForPhase(num) {
      const porFase = {
        1: [
          ["phase3-embeddings", renderPhase3Embeddings],
          ["phase3-models", renderPhase3Models],
        ],
        2: [
          ["phase4-tests", renderPhase4TestsGrid],
          ["phase4-embeddings", renderPhase4EmbeddingsGrid],
        ],
        4: [
          ["phase6-archive", renderPhase6ArchiveTable],
        ],
      };
      const lista = porFase[num] || [];
      for (const [nombre, fn] of lista) {
        try {
          fn();
        } catch (errPanel) {
          console.error(`[GuarIdA] Error renderizando '${nombre}':`, errPanel);
        }
      }
      state._dirtyCatalogPhases?.delete?.(num);
    }

    function openPhase(num, silent = false, bypassLock = false) {
      const fases = state.book?.fases || [];
      const target = fases.find((f) => f.num === num);
      if (!bypassLock && num !== 5 && target && !target.desbloqueada) {
        if (!silent) {
          showToast(`Esta página aún está cerrada. Completa primero la Fase ${state.book?.fase_actual || num - 1}.`, "info");
        }
        return;
      }
      if (num !== 5) state.lastConfigPhase = num;
      state.currentPhase = num;
      try { localStorage.setItem("guarida_current_phase", String(num)); } catch (_) {}
      const isChat = num === 5;
      document.body.classList.toggle("is-chat-view", isChat);
      const railEl = $("book-rail") || document.querySelector(".book-rail");
      document.body.classList.toggle("workspace-clean-mode", isChat && !(railEl ? !railEl.classList.contains("hidden") : false));
      updateConfigToggleButton(!isChat);
      document.querySelectorAll(".phase-page").forEach((el) => {
        el.classList.toggle("active", Number(el.getAttribute("data-phase")) === num);
      });
      renderBookRail(ctx, openPhase);
      // Carga diferida por fase: renderiza los paneles pesados de catálogo solo al entrar en su página.
      if (state._catalogLoaded && state._dirtyCatalogPhases?.has?.(num)) {
        renderCatalogPanelsForPhase(num);
      }
      if (num === 1) loadRecommendations();
      bus.emit("phase:opened", { num });
    }

    async function loadBook(autoJumpToCurrent = false) {
      const data = await api("/api/phases");
      state.book = data;
      if (data.fase_actual && data.fase_actual !== 5) state.lastConfigPhase = data.fase_actual;
      if (autoJumpToCurrent) {
        // Mantiene la fase en la que estaba el usuario tras F5; si no hay guardada, usa búnker abierto -> 1, cerrado -> 5.
        const bunkerAbierto = state.status?.bunker?.cerrado === false;
        let savedPhase = 0;
        try { savedPhase = Number(localStorage.getItem("guarida_current_phase") || 0); } catch (_) {}
        const faseInicial = savedPhase >= 1 && savedPhase <= 5 ? savedPhase : (bunkerAbierto ? 1 : 5);
        state.currentPhase = faseInicial;
        renderBookRail(ctx, openPhase);
        openPhase(faseInicial, true, true);
        setPhasesRailVisible(bunkerAbierto || faseInicial !== 5);
        return;
      }
      renderBookRail(ctx, openPhase);
      openPhase(state.currentPhase, true, state.currentPhase === 5);
      const rail = document.querySelector(".book-rail");
      setPhasesRailVisible(rail ? !rail.classList.contains("hidden") : false);
    }

    async function completePhase(num) {
      try {
        if (num === 1) {
          const llamaTool = state.tools.find((t) => t.id === "llama-server");
          if (llamaTool && !llamaTool.instalada) {
            showToast("Instalando motor local llama-server antes de continuar...", "info");
            const toolRes = await api("/api/tools/download", {
              method: "POST",
              body: JSON.stringify({ herramienta_id: "llama-server" }),
            });
            state.tools = toolRes.herramientas || [];
            renderPhase3Tools();
            await loadBook(false);
          }
          const pendingSel = getPendingSelectedModels(state);
          if (pendingSel.length > 0) {
            state.autoAdvancePhase3 = true;
            state.downloadsModelFilter = "selected";
            document.querySelectorAll("#downloads-model-filters .filter-btn").forEach((b) => {
              b.classList.toggle("active", b.getAttribute("data-filter") === "selected");
            });
            renderPhase3Models();
            showToast(`Descargando ${pendingSel.length} modelo(s) seleccionado(s) para pasar a Afinamiento...`, "info");
            await modelosApi.downloadSelectedModels(pendingSel, true);
            bus.emit("downloads:poll");
            return;
          }
        }
        const data = await api("/api/phases/complete", { method: "POST", body: JSON.stringify({ fase_num: num }) });
        state.book = data;
        const nextPhase = Math.min(5, num + 1);
        if (num < 5) {
          state.currentPhase = nextPhase;
          renderBookRail(ctx, openPhase);
          openPhase(nextPhase, true);
          showToast(`Fase ${num} completada. Pasando a la siguiente fase.`, "ok");
        } else {
          state.currentPhase = 5;
          renderBookRail(ctx, openPhase);
          openPhase(5, true);
          setPhasesRailVisible(false);
          showToast("Libro de GuarIdA completado al 100%. Abriendo terminal de Chat (puedes volver a mostrar las fases arriba).", "ok");
        }
      } catch (err) {
        showToast(err.message, "err");
      }
    }

    async function loadCatalog() {
      const data = await modelosApi.listModels();
      state.models = data.modelos || [];
      state.embWinners = data.emb_ganadores || null;
      state._catalogLoaded = true;
      // Carga diferida: solo renderiza la fase actualmente visible y marca el resto como pendientes.
      state._dirtyCatalogPhases = new Set([1, 2, 4]);
      const faseAct = Number(state.currentPhase || 1);
      if (state._dirtyCatalogPhases.has(faseAct)) {
        renderCatalogPanelsForPhase(faseAct);
      }
      try {
        updateConfigToggleButton();
      } catch (errBtn) {
        console.error("[GuarIdA] Error actualizando 'config-toggle':", errBtn);
      }
    }

    return {
      loadBook,
      renderBookRail: () => renderBookRail(ctx, openPhase),
      getPendingSelectedModels: () => getPendingSelectedModels(state),
      switchPhase4SubTab: (tab) => switchPhase4SubTab(ctx, tab),
      openPhase,
      completePhase,
      renderCompliancePill: (cump) => renderCompliancePill(esc, cump),
      loadRecommendations,
      getRecommendationInfo: (modelId) => getRecommendationInfo(state, modelId),
      loadCatalog,
    };
  }

  global.GuarIdAFasesUI = { crear };
})(window);
