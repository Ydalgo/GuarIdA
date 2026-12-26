/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Capa de datos HTTP pura para agentes, coordinador, OpenCode, tunel, temporales, Worker, OAuth y Lineas Rojas (cero DOM). */
(function (global) {
  "use strict";

  function createSistemaApi(apiFn) {
    const _call = (path, opts) => apiFn(path, opts);
    const _post = (path, body) => _call(path, { method: "POST", body: JSON.stringify(body || {}) });

    return {
      // Multi-agente y coordinador CPU
      getAgentsStatus: () => _call("/api/agents/status"),
      runAgents: (payload) => _post("/api/agents/run", payload),
      getCoordinatorStatus: () => _call("/api/coordinador/status"),
      routeCoordinator: (payload) => _post("/api/coordinador/route", payload),

      // OpenCode
      getOpenCodeStatus: (proyectoId = null) => {
        const qs = proyectoId ? `?proyecto_id=${encodeURIComponent(proyectoId)}` : "";
        return _call(`/api/opencode/status${qs}`);
      },
      syncOpenCode: (payload) => _post("/api/opencode/sync", payload),

      // Tunel HTTPS
      getTunnelStatus: () => _call("/api/tunnel/status"),
      startTunnel: () => _post("/api/tunnel/start", {}),
      stopTunnel: () => _post("/api/tunnel/stop", {}),

      // Temporales
      scanTempFiles: (incluirLogs = false) =>
        _call(`/api/system/temp-cleanup?incluir_logs=${incluirLogs ? "1" : "0"}`),
      cleanTempFiles: (incluirLogs = false) =>
        _post("/api/system/temp-cleanup", { incluir_logs: incluirLogs, dry_run: false }),

      // Local Worker
      getWorkerHealth: () => _call("/api/worker/health"),
      getWorkerMetrics: () => _call("/api/worker/metrics"),
      getWorkerTasks: (limit = 5) => _call(`/api/worker/tasks?limit=${Number(limit) || 5}`),
      enqueueWorkerTask: (payload) => _post("/api/worker/tasks", payload),

      // OAuth2
      getOAuthStatus: () => _call("/api/oauth/status"),
      startOAuth: (payload) => _post("/api/oauth/start", payload),
      refreshOAuth: (proveedor) => _post("/api/oauth/refresh", { proveedor }),

      // Lineas rojas
      getRedLines: () => _call("/api/security/red-lines"),
      saveRedLines: (payload) => _post("/api/security/red-lines", payload),
    };
  }

  global.GuarIdASistemaApi = { createSistemaApi };
})(window);
