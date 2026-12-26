/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Capa de datos HTTP pura para modelos, calibracion, embeddings y busqueda remota (cero DOM). */
(function (global) {
  "use strict";

  function createModelosApi(apiFn) {
    const _call = (path, opts) => apiFn(path, opts);
    const _post = (path, body) => _call(path, { method: "POST", body: JSON.stringify(body || {}) });

    return {
      listModels: () => _call("/api/models"),
      archiveModel: (modeloId, motivo = "") =>
        _post("/api/models/archive", { modelo_id: modeloId, motivo }),
      autoCalibrate: (modeloId, opts = {}) =>
        _post("/api/models/auto-calibrate", {
          modelo_id: modeloId,
          perfil: opts.perfil || "rapido",
          nivel: opts.nivel || "quick",
          async: opts.async !== false,
        }),
      calibrateEmbeddings: (modelos, opts = {}) =>
        _post("/api/embeddings/calibrate", {
          modelos,
          nivel: opts.nivel || "quick",
          async: opts.async !== false,
        }),
      sweepModel: (modeloId, opts = {}) =>
        _post("/api/models/sweep", {
          modelo_id: modeloId,
          perfil: opts.perfil || "rapido",
          async: opts.async !== false,
        }),
      getSpecialtiesProfile: (modeloId) =>
        _call(`/api/metrics/specialties/profile?modelo_id=${encodeURIComponent(modeloId)}`),
      searchModels: (params) => {
        const qs = params instanceof URLSearchParams ? params.toString() : new URLSearchParams(params || {}).toString();
        return _call(`/api/models/search?${qs}`);
      },
      addCatalogModel: (item) => _post("/api/models/catalog/add", item),
      downloadModel: (modeloId, async = true) =>
        _post("/api/models/download", { modelo_id: modeloId, async }),
    };
  }

  global.GuarIdAModelosApi = { createModelosApi };
})(window);
