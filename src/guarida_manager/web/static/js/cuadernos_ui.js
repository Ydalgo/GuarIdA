/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de cuadernos, seleccion de fuentes RAG, RAGs guardados, sesiones y selector nativo. */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      api,
      appendChatMessage,
      esc,
      loadMemory,
      loadProjectFilesAndAst,
      openPhase,
      showToast,
      state,
      switchPhase4SubTab,
    } = ctx;

    function getExcludedFilesSet(projectId) {
      if (!projectId) return new Set();
      try {
        const raw = localStorage.getItem(`guarida_rag_excluded_${projectId}`);
        if (!raw) return new Set();
        const arr = JSON.parse(raw);
        return Array.isArray(arr) ? new Set(arr.map(String)) : new Set();
      } catch (_) {
        return new Set();
      }
    }

    function saveExcludedFilesSet(projectId, excludedSet) {
      if (!projectId) return;
      try {
        localStorage.setItem(
          `guarida_rag_excluded_${projectId}`,
          JSON.stringify(Array.from(excludedSet))
        );
      } catch (_) {}
    }

    function getSelectedFilesForProject(projectId) {
      if (!projectId) return [];
      const allFiles = state.projectFilesByProject[projectId] || [];
      const excluded = getExcludedFilesSet(projectId);
      return allFiles.filter((f) => !excluded.has(f));
    }

    function updateRagSelectionStatus() {
      const activo = state.projects.find((p) => p.id === state.activeProjectId);
      const countEl = $("files-selection-count");
      const toggleBtn = $("btn-toggle-all-files");
      const tagEl = $("composer-project-tag");
      const modeEl = $("rag-mode-select");
      const titleEl = $("notebook-title-display");
      if (!activo) {
        if (titleEl) titleEl.textContent = "Cuaderno sin título";
        if (countEl) countEl.textContent = "";
        if (toggleBtn) toggleBtn.textContent = "Ninguno";
        if (modeEl) {
          modeEl.value = "general";
          modeEl.disabled = true;
        }
        if (tagEl) {
          tagEl.textContent = "0 fuentes";
          tagEl.title = "RAG inactivo (modo general con pesos del modelo)";
        }
        return;
      }
      if (titleEl) titleEl.textContent = activo.nombre;
      const allFiles = state.projectFilesByProject[activo.id];
      if (!Array.isArray(allFiles)) {
        if (modeEl) {
          modeEl.disabled = false;
          modeEl.value = state.ragMode || "exclusivo";
        }
        const nDocs = Number(activo.documentos_count || 0);
        if (tagEl) tagEl.textContent = `${nDocs} ${nDocs === 1 ? "fuente" : "fuentes"}`;
        return;
      }
      const total = allFiles.length;
      const selectedCount = getSelectedFilesForProject(activo.id).length;
      if (countEl) countEl.textContent = total > 0 ? `(${selectedCount}/${total})` : "";
      if (toggleBtn) {
        toggleBtn.textContent = selectedCount === 0 ? "Todos" : "Ninguno";
        toggleBtn.disabled = total === 0;
      }
      const sinDocs = total === 0 || selectedCount === 0;
      if (modeEl) {
        modeEl.disabled = sinDocs;
        modeEl.value = sinDocs ? "general" : state.ragMode || "exclusivo";
      }
      const modoEfectivo = sinDocs ? "general" : state.ragMode || "exclusivo";
      if (tagEl) {
        const fWord = selectedCount === 1 ? "fuente" : "fuentes";
        if (modoEfectivo === "general") {
          tagEl.textContent = "0 fuentes";
          tagEl.title = "Modo General activo: responde solo con los pesos internos del LLM";
        } else if (modoEfectivo === "complementario") {
          tagEl.textContent = `${selectedCount} ${fWord} · orientativo`;
          tagEl.title = `Proyecto ${activo.nombre}: RAG complementario (${selectedCount}/${total})`;
        } else {
          tagEl.textContent = `${selectedCount} ${fWord}`;
          tagEl.title = `Proyecto ${activo.nombre}: RAG referencia exclusiva (${selectedCount}/${total})`;
        }
      }
    }

    function renderEmptyFilesState() {
      if ($("project-files-list")) {
        $("project-files-list").innerHTML = `
          <div class="sources-empty-state">
            <strong>Las fuentes guardadas aparecerán aquí</strong>
            <p>Añade archivos o carpetas arriba para hacer preguntas con citas exactas o conversa libremente.</p>
          </div>
        `;
      }
    }

    async function startEmptyNotebook() {
      state.activeProjectId = null;
      state.activeSessionId = null;
      $("active-session-pill").textContent = "Nueva sesión";
      $("chat-messages").innerHTML = "";
      $("chat-hero").classList.remove("hidden");
      renderProjects();
      renderEmptyFilesState();
      updateRagSelectionStatus();
      await Promise.all([loadSessions(), loadMemory()]);
    }

    async function loadSavedRagsList() {
      const drawer = $("saved-rags-drawer");
      if (!drawer) return;
      try {
        const data = await api("/api/rags/saved");
        const rags = data.rags || [];
        drawer.innerHTML = rags.length
          ? rags
              .map(
                (r) => `
                  <div class="saved-rag-row">
                    <div class="saved-rag-info">
                      <span class="saved-rag-name" title="${esc(r.archivo)}">${esc(r.nombre)}</span>
                      <span class="saved-rag-meta">${r.documentos_count || 0} docs · ${r.chunks_count || 0} frag.</span>
                    </div>
                    <button type="button" class="btn btn-outline btn-xs" data-load-rag="${esc(r.archivo)}">Cargar</button>
                  </div>
                `
              )
              .join("")
          : `<div class="muted-text">Aún no hay RAGs guardados.</div>`;

        drawer.querySelectorAll("[data-load-rag]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const archivo = btn.getAttribute("data-load-rag");
            if (!archivo) return;
            try {
              const res = await api("/api/rags/load", {
                method: "POST",
                body: JSON.stringify({ archivo }),
              });
              showToast(`RAG '${res.proyecto.nombre}' cargado al instante`, "ok");
              drawer.classList.add("hidden");
              await loadProjects();
              await selectProject(res.proyecto.id);
            } catch (err) {
              showToast(err.message, "err");
            }
          });
        });
      } catch (err) {
        drawer.innerHTML = `<div class="muted-text">${esc(err.message)}</div>`;
      }
    }

    async function loadProjects() {
      const data = await api("/api/projects");
      state.projects = data.proyectos || [];
      if (!state.activeProjectId && state.projects.length && !state.startedEmptyNotebook) {
        state.activeProjectId = state.projects[0].id;
      }
      renderProjects();
      if (state.activeProjectId) {
        await loadProjectFilesAndAst(state.activeProjectId);
      } else {
        renderEmptyFilesState();
        updateRagSelectionStatus();
      }
    }

    function renderProjects() {
      const list = $("projects-list");
      if (!list) return;
      if (!state.projects.length) {
        list.innerHTML = `<div class="muted-text">Aún no hay cuadernos creados.</div>`;
        $("active-context-badge").textContent = "Sin proyecto activo";
        updateRagSelectionStatus();
        return;
      }

      list.innerHTML = state.projects
        .map((p) => {
          const active = p.id === state.activeProjectId ? "active" : "";
          return `
            <div class="list-card ${active}" data-project-id="${esc(p.id)}">
              <div class="list-card-top">
                <span>${esc(p.nombre)}</span>
                <span class="panel-actions">
                  <span class="badge badge-indigo">${p.documentos_count ?? 0} docs</span>
                  <button type="button" class="card-delete-btn" data-delete-project="${esc(p.id)}" title="Eliminar cuaderno">&#10005;</button>
                </span>
              </div>
              <div class="list-card-sub" title="${esc(p.ruta_directorio)}">${esc(p.ruta_directorio)}</div>
            </div>
          `;
        })
        .join("");

      list.querySelectorAll("[data-project-id]").forEach((el) => {
        el.addEventListener("click", () => {
          state.startedEmptyNotebook = false;
          selectProject(el.getAttribute("data-project-id"));
        });
      });

      list.querySelectorAll("[data-delete-project]").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const pid = btn.getAttribute("data-delete-project");
          if (!pid) return;
          try {
            await api("/api/projects", { method: "DELETE", body: JSON.stringify({ proyecto_id: pid }) });
            if (state.activeProjectId === pid) state.activeProjectId = null;
            showToast("Cuaderno eliminado", "ok");
            await loadProjects();
          } catch (err) {
            showToast(err.message, "err");
          }
        });
      });

      const activo = state.projects.find((p) => p.id === state.activeProjectId);
      $("active-context-badge").textContent = activo
        ? `Proyecto: ${activo.nombre}`
        : "Cuaderno vacío (sin RAG)";
      updateRagSelectionStatus();
      renderAstProjectsSelect();
    }

    function renderAstProjectsSelect() {
      const sel = $("ast-project-select");
      if (!sel) return;
      if (!state.projects.length) {
        sel.innerHTML = `<option value="">Sin proyecto indexado</option>`;
        return;
      }
      sel.innerHTML = state.projects
        .map((p) => `<option value="${esc(p.id)}">${esc(p.nombre)} (${p.documentos_count ?? 0} docs)</option>`)
        .join("");
      if (state.activeProjectId) sel.value = String(state.activeProjectId);
    }

    function renderAstEmptyProjectState() {
      if ($("ast-nodes-count")) $("ast-nodes-count").textContent = "0";
      if ($("ast-edges-count")) $("ast-edges-count").textContent = "0";
      if ($("ast-nodes-container")) {
        $("ast-nodes-container").innerHTML = `
          <div class="muted-text">
            Aún no hay ningún proyecto indexado. Añade una carpeta en la <strong>Fase 4 (Chat)</strong> para explorar su grafo AST aquí.
            <div style="margin-top:8px;"><button type="button" class="btn btn-outline btn-xs" id="btn-ast-goto-phase8">Ir a Fase 4 (Chat)</button></div>
          </div>
        `;
        $("btn-ast-goto-phase8")?.addEventListener("click", () => {
          openPhase(4);
          switchPhase4SubTab("chat");
        });
      }
      if ($("ast-expansion-container")) {
        $("ast-expansion-container").innerHTML = `<div class="muted-text">Selecciona un proyecto y un nodo AST para expandir dependencias en 2 saltos.</div>`;
      }
    }

    async function selectProject(projectId) {
      state.activeProjectId = projectId;
      renderProjects();
      await Promise.all([loadProjectFilesAndAst(projectId), loadSessions(), loadMemory()]);
    }

    async function loadSessions() {
      const qs = state.activeProjectId ? `?proyecto_id=${encodeURIComponent(state.activeProjectId)}` : "";
      const data = await api(`/api/sessions${qs}`);
      state.sessions = data.sesiones || [];
      const list = $("sessions-list");
      if (!list) return;
      list.innerHTML = state.sessions.length
        ? state.sessions
            .map((s) => {
              const act = s.id === state.activeSessionId ? "active" : "";
              return `
                <div class="list-card ${act}" data-session-id="${esc(s.id)}">
                  <div class="list-card-top">
                    <span>${esc(s.titulo || "Sesión " + s.id)}</span>
                    <span class="panel-actions">
                      <span class="badge">${esc(s.modelo_id || "local")}</span>
                      <button type="button" class="card-delete-btn" data-delete-session="${esc(s.id)}" title="Eliminar chat del historial">&#10005;</button>
                    </span>
                  </div>
                  <div class="list-card-sub">ID ${esc(s.id)}</div>
                </div>
              `;
            })
            .join("")
        : `<div class="muted-text">Pulsa <strong>+ Nuevo chat</strong> o envía un mensaje.</div>`;

      list.querySelectorAll("[data-session-id]").forEach((el) => {
        el.addEventListener("click", () => openSession(el.getAttribute("data-session-id")));
      });
      list.querySelectorAll("[data-delete-session]").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const sid = btn.getAttribute("data-delete-session");
          if (!sid) return;
          try {
            await api("/api/sessions", { method: "DELETE", body: JSON.stringify({ sesion_id: sid }) });
            if (state.activeSessionId === sid) {
              state.activeSessionId = null;
              $("active-session-pill").textContent = "Nueva sesión";
              $("chat-messages").innerHTML = "";
              $("chat-hero").classList.remove("hidden");
            }
            showToast("Chat eliminado del historial", "ok");
            await loadSessions();
          } catch (err) {
            showToast(err.message, "err");
          }
        });
      });
    }

    async function openSession(sessionId) {
      state.activeSessionId = sessionId;
      $("active-session-pill").textContent = `Sesión: ${sessionId}`;
      const data = await api(`/api/sessions/messages?sesion_id=${encodeURIComponent(sessionId)}`);
      const msgs = data.mensajes || [];
      $("chat-messages").innerHTML = "";
      if (msgs.length) {
        $("chat-hero").classList.add("hidden");
        for (const m of msgs) appendChatMessage(m.rol, m.contenido, m.fuentes || [], null);
      } else {
        $("chat-hero").classList.remove("hidden");
      }
      renderSessionsHighlight();
      await loadMemory();
    }

    function renderSessionsHighlight() {
      document.querySelectorAll("[data-session-id]").forEach((el) => {
        el.classList.toggle("active", el.getAttribute("data-session-id") === state.activeSessionId);
      });
    }

    async function pickNativePath(modo) {
      try {
        const res = await api("/api/fs/pick", { method: "POST", body: JSON.stringify({ modo }) });
        if (res.cancelado || !res.ok) return;
        if (modo === "files" && Array.isArray(res.archivos_rutas) && res.archivos_rutas.length) {
          if (state.activeProjectId) {
            const added = await api("/api/projects/files/add", {
              method: "POST",
              body: JSON.stringify({ proyecto_id: state.activeProjectId, archivos: res.archivos_rutas }),
            });
            showToast(`Añadido(s) ${added.archivos_anadidos} archivo(s) al RAG actual`, "ok");
            await loadProjects();
            return;
          }
          const created = await api("/api/projects/from-files", {
            method: "POST",
            body: JSON.stringify({ nombre: res.nombre_sugerido || "Cuaderno", archivos: res.archivos_rutas }),
          });
          state.startedEmptyNotebook = false;
          showToast(`'${created.proyecto.nombre}' indexado correctamente`, "ok");
          await loadProjects();
          await selectProject(created.proyecto.id);
          return;
        }
        const created = await api("/api/projects", {
          method: "POST",
          body: JSON.stringify({
            nombre: res.nombre_sugerido || "Proyecto",
            ruta_directorio: res.ruta,
            descripcion: modo === "files" ? `Archivos: ${(res.archivos || []).join(", ")}` : "",
          }),
        });
        state.startedEmptyNotebook = false;
        showToast(`'${created.proyecto.nombre}' indexado correctamente`, "ok");
        await loadProjects();
        await selectProject(created.proyecto.id);
      } catch (err) {
        showToast(err.message, "err");
      }
    }

    return {
      getExcludedFilesSet,
      saveExcludedFilesSet,
      getSelectedFilesForProject,
      updateRagSelectionStatus,
      renderEmptyFilesState,
      startEmptyNotebook,
      loadSavedRagsList,
      loadProjects,
      renderProjects,
      renderAstProjectsSelect,
      renderAstEmptyProjectState,
      selectProject,
      loadSessions,
      openSession,
      renderSessionsHighlight,
      pickNativePath,
    };
  }

  global.GuarIdACuadernosUI = { crear };
})(window);
