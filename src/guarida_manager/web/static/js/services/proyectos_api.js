/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Capa de datos HTTP pura para proyectos, cuadernos, RAGs guardados, sesiones y selector nativo (cero DOM). */
(function (global) {
  "use strict";

  function createProyectosApi(apiFn) {
    const _call = (path, opts) => apiFn(path, opts);
    const _post = (path, body) => _call(path, { method: "POST", body: JSON.stringify(body || {}) });
    const _del = (path, body) => _call(path, { method: "DELETE", body: JSON.stringify(body || {}) });

    return {
      listProjects: () => _call("/api/projects"),
      createProject: (payload) => _post("/api/projects", payload),
      createProjectFromFiles: (nombre, archivos) =>
        _post("/api/projects/from-files", { nombre, archivos }),
      addProjectFiles: (proyectoId, archivos) =>
        _post("/api/projects/files/add", { proyecto_id: proyectoId, archivos }),
      deleteProject: (proyectoId) => _del("/api/projects", { proyecto_id: proyectoId }),
      listSavedRags: () => _call("/api/rags/saved"),
      loadSavedRag: (archivo) => _post("/api/rags/load", { archivo }),
      listSessions: (proyectoId = null) => {
        const qs = proyectoId ? `?proyecto_id=${encodeURIComponent(proyectoId)}` : "";
        return _call(`/api/sessions${qs}`);
      },
      getSessionMessages: (sesionId) =>
        _call(`/api/sessions/messages?sesion_id=${encodeURIComponent(sesionId)}`),
      deleteSession: (sesionId) => _del("/api/sessions", { sesion_id: sesionId }),
      pickNativePath: (modo) => _post("/api/fs/pick", { modo }),
    };
  }

  global.GuarIdAProyectosApi = { createProyectosApi };
})(window);
