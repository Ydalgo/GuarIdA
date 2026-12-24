/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Carga y renderizado de fuentes RAG y grafo AST de proyecto */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      api,
      esc,
      getExcludedFilesSet,
      loadProjects,
      saveExcludedFilesSet,
      showToast,
      state,
      updateRagSelectionStatus,
    } = ctx;

  async function loadProjectFilesAndAst(projectId, semilla = "") {
    const qs = new URLSearchParams({ proyecto_id: projectId });
    if (semilla) qs.set("semilla", semilla);
    const data = await api(`/api/projects/files?${qs.toString()}`);
    state.astData = data;

    const archivos = data.documentos || [];
    state.projectFilesByProject[projectId] = archivos.map((d) => d.ruta_relativa);
    const excluded = getExcludedFilesSet(projectId);
    if ($("project-files-list")) {
      $("project-files-list").innerHTML = archivos.length
        ? archivos
            .map((d) => {
              const checked = !excluded.has(d.ruta_relativa);
              return `
                <label class="file-row file-row-selectable ${checked ? "" : "is-unselected"}" title="${esc(d.ruta_relativa)}">
                  <span class="file-row-left">
                    <input type="checkbox" class="file-selector-cb" data-file-path="${esc(d.ruta_relativa)}" ${checked ? "checked" : ""} />
                    <span class="file-name">${esc(d.ruta_relativa)}</span>
                  </span>
                  <span class="panel-actions">
                    <span class="badge badge-muted">${d.nodos_ast_count || 0} AST</span>
                    <button type="button" class="file-delete-btn" data-delete-file="${esc(d.ruta_relativa)}" title="Eliminar archivo del RAG">&#10005;</button>
                  </span>
                </label>
              `;
            })
            .join("")
        : `
            <div class="sources-empty-state">
              <strong>Las fuentes guardadas aparecerán aquí</strong>
              <p>Añade archivos o carpetas arriba para hacer preguntas con citas exactas o conversa libremente.</p>
            </div>
          `;

      $("project-files-list").querySelectorAll(".file-delete-btn").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          const rel = btn.getAttribute("data-delete-file");
          if (!rel) return;
          try {
            await api("/api/projects/files", {
              method: "DELETE",
              body: JSON.stringify({ proyecto_id: projectId, ruta_relativa: rel }),
            });
            const excl = getExcludedFilesSet(projectId);
            if (excl.delete(rel)) saveExcludedFilesSet(projectId, excl);
            showToast(`Archivo '${rel}' eliminado del RAG`, "ok");
            await loadProjects();
          } catch (err) {
            showToast(err.message, "err");
          }
        });
      });

      $("project-files-list").querySelectorAll(".file-selector-cb").forEach((cb) => {
        cb.addEventListener("change", () => {
          const path = cb.getAttribute("data-file-path");
          if (!path) return;
          const excl = getExcludedFilesSet(projectId);
          if (cb.checked) {
            excl.delete(path);
            cb.closest(".file-row")?.classList.remove("is-unselected");
          } else {
            excl.add(path);
            cb.closest(".file-row")?.classList.add("is-unselected");
          }
          saveExcludedFilesSet(projectId, excl);
          updateRagSelectionStatus();
        });
      });
    }
    updateRagSelectionStatus();

    const nodos = data.nodos_ast || [];
    const exp = data.expansion || [];
    const rels = data.relaciones_ast || [];
    if ($("ast-nodes-count")) $("ast-nodes-count").textContent = String(nodos.length);
    if ($("ast-edges-count")) $("ast-edges-count").textContent = String(exp.length || rels.length);

    if ($("ast-nodes-container")) {
      $("ast-nodes-container").innerHTML = nodos.length
        ? nodos
            .slice(0, 120)
            .map(
              (n) => `
                <div class="list-card" data-seed-node="${esc(n.id_nodo)}">
                  <div class="list-card-top">
                    <span>${esc(n.nombre)}</span>
                    <span class="badge badge-cyan">${esc(n.tipo)}</span>
                  </div>
                  <div class="list-card-sub">${esc(n.ruta_archivo)}:${n.linea_inicio}-${n.linea_fin}</div>
                </div>
              `
            )
            .join("")
        : `<div class="muted-text">No hay nodos AST en este proyecto.</div>`;

      $("ast-nodes-container").querySelectorAll("[data-seed-node]").forEach((el) => {
        el.addEventListener("click", () => {
          const id = el.getAttribute("data-seed-node");
          $("ast-seed-input").value = id;
          loadProjectFilesAndAst(projectId, id);
        });
      });
    }

    const listaRel = exp.length ? exp : rels;
    if ($("ast-expansion-container")) {
      $("ast-expansion-container").innerHTML = listaRel.length
        ? listaRel
            .slice(0, 120)
            .map((r) => {
              if (r.profundidad != null) {
                return `
                  <div class="list-card">
                    <div class="list-card-top">
                      <span>${esc(r.nombre)}</span>
                      <span class="badge badge-indigo">Hop ${r.profundidad}</span>
                    </div>
                    <div class="list-card-sub">${esc(r.relaciones || "")} · ${esc(r.ruta_archivo)}:${r.linea_inicio}</div>
                  </div>
                `;
              }
              return `
                <div class="list-card">
                  <div class="list-card-top">
                    <span>${esc(r.origen_id)}</span>
                    <span class="badge badge-muted">${esc(r.tipo_relacion)}</span>
                  </div>
                  <div class="list-card-sub">&rarr; ${esc(r.destino_id)}</div>
                </div>
              `;
            })
            .join("")
        : `<div class="muted-text">Selecciona un nodo AST o introduce un símbolo semilla.</div>`;
    }
  }

    return { loadProjectFilesAndAst };
  }

  global.GuarIdAProyectosUI = { crear };
})(window);
