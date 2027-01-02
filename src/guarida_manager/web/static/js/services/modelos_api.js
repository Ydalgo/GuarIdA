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
      getRecommendations: (objetivo = "equilibrado") =>
        _call(`/api/models/recommendations?objetivo=${encodeURIComponent(objetivo)}`),
      downloadSelectedModels: (modelos, async = true) =>
        _post("/api/models/download-selected", { modelos, async }),
      archiveModel: (modeloId, motivo = "") =>
        _post("/api/models/archive", { modelo_id: modeloId, motivo }),
      autoCalibrate: (modeloId, opts = {}) =>
        _post("/api/models/auto-calibrate", {
          modelo_id: modeloId,
          perfil: opts.perfil || "rapido",
          nivel: opts.nivel || "quick",
          ...(opts.modo_evaluacion ? { modo_evaluacion: opts.modo_evaluacion } : {}),
          ...(opts.modo_cam ? { modo_cam: opts.modo_cam } : {}),
          async: opts.async !== false,
        }),
      calibrateCam: (modeloId, modo = "rapido") =>
        _post("/api/models/calibrate-cam", { modelo_id: modeloId, modo, async: true }),
      evaluateSpecialties: (modeloId, opts = {}) =>
        _post("/api/models/evaluate-specialties", {
          modelo_id: modeloId,
          capa: opts.capa || "rapida",
          modo: opts.modo || "auto",
          ...(Array.isArray(opts.especialidades) && opts.especialidades.length ? { especialidades: opts.especialidades } : {}),
          ...(Array.isArray(opts.temperaturas) ? { temperaturas: opts.temperaturas } : {}),
          async: opts.async !== false,
        }),
      calibratePrecision: (modelos, opts = {}) =>
        _post("/api/models/calibrate-precision", {
          modelos,
          nivel: opts.nivel || "quick",
          modo_evaluacion: opts.modo_evaluacion || "auto",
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
          perfil: opts.perfil || "estandar",
          ...(opts.objetivo_scoring ? { objetivo_scoring: opts.objetivo_scoring } : {}),
          async: opts.async !== false,
        }),
      getAffinityMatrix: (modeloId = "") =>
        _call(
          modeloId
            ? `/api/evaluation/b2-matrix?modelo_id=${encodeURIComponent(modeloId)}`
            : "/api/evaluation/b2-matrix"
        ),
      evaluateAffinityMatrix: (opts = {}) =>
        _post("/api/evaluation/b2-matrix", {
          ...(Array.isArray(opts.embeddings_ids) ? { embeddings_ids: opts.embeddings_ids } : {}),
          ...(Array.isArray(opts.generativos_ids) ? { generativos_ids: opts.generativos_ids } : {}),
          split: opts.split || "TEST",
          modalidad: opts.modalidad || "STANDARD",
          ...(opts.categoria_norma ? { categoria_norma: opts.categoria_norma } : {}),
        }),
      getSpecialtiesProfile: (modeloId) =>
        _call(`/api/metrics/specialties/profile?modelo_id=${encodeURIComponent(modeloId)}`),
      getSpecialtiesHistory: (modeloId) =>
        _call(`/api/metrics/specialties/history?modelo_id=${encodeURIComponent(modeloId)}`),
      searchModels: (params) => {
        const qs = params instanceof URLSearchParams ? params.toString() : new URLSearchParams(params || {}).toString();
        return _call(`/api/models/search?${qs}`);
      },
      addCatalogModel: (item) => _post("/api/models/catalog/add", item),
      refreshCatalogPipeline: (opts = {}) => _post("/api/models/catalog/refresh", opts),
      discardCatalogCandidate: (modeloId, motivo = "") =>
        _post("/api/models/catalog/discard-candidate", { modelo_id: modeloId, motivo }),
      downloadModel: (modeloId, async = true) =>
        _post("/api/models/download", { modelo_id: modeloId, async }),
      getV2Status: () => _call("/api/v2/status"),
      getV2Results: (modeloId = "") =>
        _call(modeloId ? `/api/v2/results?modelo_id=${encodeURIComponent(modeloId)}` : "/api/v2/results"),
      runV2Specialties: (modeloId, opts = {}) =>
        _post("/api/v2/run-specialties", {
          modelo_id: modeloId,
          ...(Array.isArray(opts.especialidades) && opts.especialidades.length
            ? { especialidades: opts.especialidades }
            : {}),
          grupo: opts.grupo || "tecnicas",
          modo_ejecucion: opts.modo_ejecucion || "escalera_adaptativa",
          ...(opts.temperatura !== undefined && opts.temperatura !== null ? { temperatura: opts.temperatura } : {}),
          async: opts.async !== false,
        }),
      runV2Cam: (modeloId, opts = {}) =>
        _post("/api/v2/run-cam", {
          modelo_id: modeloId,
          async: opts.async !== false,
        }),
      runV2Embedding: (modeloId, opts = {}) =>
        _post("/api/v2/run-embedding", {
          modelo_id: modeloId,
          async: opts.async !== false,
        }),
      runV2Auto: (modeloId, opts = {}) =>
        _post("/api/v2/run-auto", {
          modelo_id: modeloId,
          modo_ejecucion: opts.modo_ejecucion || "escalera_adaptativa",
          incluir_barrido_hw: opts.incluir_barrido_hw !== false,
          perfil_barrido: opts.perfil_barrido || "estandar",
          objetivo_scoring: opts.objetivo_scoring || "equilibrado",
          async: opts.async !== false,
        }),
    };
  }

  global.GuarIdAModelosApi = { createModelosApi };
})(window);
